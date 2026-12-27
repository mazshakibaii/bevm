#!/usr/bin/env python3
"""Freeze every blockchain_test from Paris to Amsterdam, without choosing any. See README.md.

  python3 -B adapters/block/freeze.py ~/sprint/fixtures.tar.gz ~/sprint/blocks

Reads the pinned archive once and writes a new folder, with a folder for each network in archive order:
  NETWORK/inputs.jsonl   what an engine may see, one line for each test
  NETWORK/answers.jsonl  the test's own answers, line for line
  summary.json           archive pin, counts and the SHA-256 of each file
A changed, missing or unlisted test stops the freeze and leaves no folder. Exit 0 when sound, 2 otherwise.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "state"))
from corpus_freeze import compact, file_hash
from extract import content_hash, parity, require

# Tests and blocks of each network, counted apart from this program.
NETWORKS = {
    "Paris": (4383, 5881), "ParisToShanghaiAtTime15k": (40, 80), "Shanghai": (4628, 6157), "ShanghaiToCancunAtTime15k": (60, 296),
    "Cancun": (12875, 14610), "CancunToPragueAtTime15k": (87, 846), "Prague": (16540, 18931), "PragueToOsakaAtTime15k": (66, 132),
    "Osaka": (17463, 19905), "OsakaToBPO1AtTime15k": (25, 453), "BPO1": (190, 298), "BPO1ToBPO2AtTime15k": (24, 455), "BPO2": (190, 298),
    "BPO2ToAmsterdamAtTime15k": (193, 409), "Amsterdam": (26417, 32821),
    "AmsterdamToBPOIncreaseAtTime15k": (26, 456), "AmsterdamBPOIncrease": (190, 298),
    "AmsterdamToBPODecreaseAtTime15k": (24, 474), "AmsterdamBPODecrease": (190, 298)}
FILES = ("inputs.jsonl", "answers.jsonl")


def case_id(test):
    """The id of a test in both files. The test's own name often says what is wrong with a block, so no engine gets it."""
    return hashlib.sha256(test.encode()).hexdigest()[:16]


def rules(network, time):
    """The fork whose rules hold at a time, and the name of its blob parameters in the test's config."""
    old, _, new = network.removesuffix("AtTime15k").partition("To")
    name = new if new and time >= 15_000 else old
    if name in ("BPOIncrease", "BPODecrease"):
        name = "Amsterdam" + name
    return "Osaka" if name.startswith("BPO") else "Amsterdam" if name.startswith("Amsterdam") else name, name


def header(block):
    """The bytes of the first item in a block's list."""
    raw = bytes.fromhex(block[2:])

    def content(at):
        wide = max(raw[at] - 0xf7, 0)
        start = at + 1 + wide
        return start, start + (int.from_bytes(raw[at + 1:start]) if wide else raw[at] - 0xc0)
    first, _ = content(0)
    return "0x" + raw[first:content(first)[1]].hex()


def rlp(item):
    """A list, or a byte string in hex."""
    raw = b"".join(map(rlp, item)) if isinstance(item, list) else bytes.fromhex(item[2:])
    base = 0xc0 if isinstance(item, list) else 0x80
    if base == 0x80 and len(raw) == 1 and raw[0] < 0x80:
        return raw
    size = len(raw).to_bytes((len(raw).bit_length() + 7) // 8)
    return (bytes([base + len(raw)]) if len(raw) < 56 else bytes([base + 55 + len(size)]) + size) + raw


def access_list(accounts):
    """The RLP of the list beside a block (EIP-7928), with everything in the order of the test, which may be wrong."""
    def number(text):
        value = int(text, 16)
        return "0x" + value.to_bytes((value.bit_length() + 7) // 8).hex()

    def changes(rows, name, read=number):
        return [[number(r["blockAccessIndex"]), read(r[name])] for r in rows]
    return "0x" + rlp([[a["address"], [[number(s["slot"]), changes(s["slotChanges"], "postValue")] for s in a["storageChanges"]],
                        [number(slot) for slot in a["storageReads"]], changes(a["balanceChanges"], "postBalance"),
                        changes(a["nonceChanges"], "postNonce"), changes(a["codeChanges"], "newCode", str)] for a in accounts]).hex()


def split(test, path, case):
    """Return a test's input and its answers. The input shows neither which block is invalid, apart from the four in README.md, nor any expected value."""
    network, schedule = case["network"], case["config"].get("blobSchedule", {})
    head, blocks, answers = case["genesisBlockHeader"]["hash"], [], []
    for block in case["blocks"]:
        shown = block.get("rlp_decoded", block).get("blockHeader")
        require(shown or "To" not in network, f"A block has no time to choose its fork by: {test}")
        fork, name = rules(network, int(shown["timestamp"], 16) if shown else 0)
        blob = None if fork in ("Paris", "Shanghai") else {
            new: int(schedule[name][old], 16) for new, old in (("target", "target"), ("max", "max"), ("fraction", "baseFeeUpdateFraction"))}
        beside = block.get("rlp_decoded", block).get("blockAccessList")
        blocks.append({"rlp": block["rlp"], "accessList": None if beside is None else access_list(beside), "fork": fork, "blob": blob})
        if "expectException" in block:
            reasons = [e.partition(".") for e in block["expectException"].split("|")]
            require(all(kind in ("BlockException", "TransactionException") and why for kind, _, why in reasons), f"Unknown reason: {test}")
            answers.append([why for _, _, why in reasons])
        else:
            require(shown["parentHash"] == head, f"The parent of a valid block is not the last valid one: {test}")
            head = shown["hash"]
            answers.append(None)
    require(blocks and head == case["lastblockhash"], f"The test ends on another block than the last valid block: {test}")
    require(None in answers or case["postState"] == case["pre"], f"A refused block changed the state: {test}")
    number = case_id(test)
    return ({"id": number, "chainId": int(case["config"]["chainid"], 16), "genesis": header(case["genesisRLP"]), "pre": case["pre"], "blocks": blocks},
            {"id": number, "test": test, "path": path, "blocks": answers, "head": head, "post": case["postState"]})


def write(archive, folder, networks):
    """Stream the archive once. Every indexed test must appear, and nothing else in the same folders."""
    index = parity.prepare(parity.verify_archive(archive, parity.PIN), parity.PIN["counts"])
    wanted = {}
    for row in index:
        if row["format"] == "blockchain_test" and row["fork"] in networks:
            wanted.setdefault("fixtures/" + row["json_path"], {})[row["id"]] = row
    folders = tuple(f"fixtures/blockchain_tests/for_{n.lower()}/" for n in networks)
    counts, seen = {n: [0, 0, 0] for n in networks}, set()
    files = {}
    try:
        for network in networks:
            (folder / network).mkdir()
            files[network] = [(folder / network / name).open("x") for name in FILES]
        with tarfile.open(archive, "r|gz") as tar:
            for member in tar:
                if not member.isfile() or not (member.name in wanted or member.name.startswith(folders)):
                    continue
                rows = wanted.pop(member.name, None)
                require(rows is not None, f"File repeated or not in the index: {member.name}")
                cases = json.load(tar.extractfile(member))
                require(set(cases) == set(rows), f"Tests differ from the index: {member.name}")
                for test, case in cases.items():
                    require(content_hash(case) == rows[test]["fixture_hash"], f"Test content differs: {test}")
                    network = case["network"]
                    require(network == rows[test]["fork"], f"Network differs from the index: {test}")
                    given, want = split(test, rows[test]["json_path"], case)
                    require(given["id"] not in seen, f"Ids collide: {test}")
                    seen.add(given["id"])
                    for file, row in zip(files[network], (given, want)):
                        file.write(compact(row))
                    for n, more in enumerate((1, len(want["blocks"]), sum(b is not None for b in want["blocks"]))):
                        counts[network][n] += more
    finally:
        for file in (f for pair in files.values() for f in pair):
            file.close()
    require(not wanted, f"Archive lacks {sorted(wanted)[:5]}")
    for network, expected in networks.items():
        require(tuple(counts[network][:2]) == expected, f"{network} has {counts[network][:2]} tests and blocks, expected {expected}")
    return {"archive": {k: parity.PIN[k] for k in ("bytes", "sha256")},
            "tests": sum(c[0] for c in counts.values()), "blocks": sum(c[1] for c in counts.values()),
            "networks": {network: {"tests": tests, "blocks": blocks, "invalidBlocks": invalid,
                                   "sha256": {name: file_hash(folder / network / name) for name in FILES}}
                         for network, (tests, blocks, invalid) in counts.items()}}


def freeze(archive, folder, networks=NETWORKS):
    """Write the new folder and return its summary."""
    if folder.exists():
        raise FileExistsError(f"{folder} exists")
    partial = folder.with_name(folder.name + ".partial")
    partial.mkdir(parents=True)
    try:
        summary = write(archive, partial, networks)
        (partial / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
        partial.rename(folder)
    except BaseException:
        shutil.rmtree(partial)
        raise
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("archive", type=Path)
    p.add_argument("folder", type=Path, help="New folder")
    args = p.parse_args()
    summary = freeze(args.archive, args.folder)
    print(f"{summary['tests']} tests and {summary['blocks']} blocks frozen")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, IndexError, OSError, tarfile.TarError, EOFError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
