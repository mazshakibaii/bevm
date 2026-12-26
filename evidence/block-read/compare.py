"""Give every block of the frozen corpus to host.blood, and compare what it says with the official tests. Exit 1 if anything is wrong.

compare.py REPOSITORY CORPUS HOST

A valid block must be read and its header accepted. Its hash must be the one that the next valid block names as its parent, or the test's
last hash. An invalid block may be refused only for a reason that its test allows. One that is not refused is left to the run of the block,
unless its test allows a reason that belongs to the header alone.
"""
import collections
import json
from pathlib import Path
import subprocess
import sys

root, corpus, host = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path[:0] = [str(root / "adapters/state"), str(root / "adapters/block")]
from freeze import file_hash, header  # noqa: E402

FORKS = ["Paris", "Shanghai", "Cancun", "Prague", "Osaka", "Amsterdam"]
HEADER = {"INCORRECT_EXCESS_BLOB_GAS", "INVALID_GASLIMIT", "INVALID_BASEFEE_PER_GAS", "INVALID_GAS_USED_ABOVE_LIMIT", "RLP_BLOCK_LIMIT_EXCEEDED"}
counts, wrong, lines, want = collections.Counter(), [], [], []


def named_parent(head):
    """The first field of a header, which is always 32 bytes, so it is the 33 bytes behind the head of the list."""
    raw = bytes.fromhex(head[2:])
    at = 1 + max(raw[0] - 0xF7, 0)
    assert raw[at] == 0xA0
    return raw[at + 1:at + 33].hex()


def flush():
    done = subprocess.run([host], input="\n".join(lines).encode(), stdout=subprocess.PIPE, check=True)
    rows = done.stdout.decode().splitlines()
    assert len(rows) == len(want)
    for row, (test, allowed, expected) in zip(rows, want):
        got, verdict = row.split(" ", 1)
        if allowed is None:
            kind = "valid, accepted with its hash" if (got, verdict) == (expected, "valid") else "valid, WRONG"
        elif verdict == "valid":
            kind = "invalid, WRONGLY accepted" if HEADER & set(allowed) else "invalid, left to the run"
            counts["left to the run", "|".join(sorted(allowed))] += 1
        else:
            kind = "invalid, refused for an allowed reason" if verdict in allowed else "invalid, WRONG reason"
            counts["refused", verdict] += 1
        counts["blocks", kind] += 1
        if "WRONG" in kind:
            wrong.append((test, kind, verdict))
    lines.clear()
    want.clear()


size = 0
for network, pin in json.loads((root / "evidence/block-corpus/summary.json").read_text())["networks"].items():
    files = {name: corpus / network / name for name in pin["sha256"]}
    assert all(file_hash(path) == pin["sha256"][name] for name, path in files.items()), network
    for given, answer in zip(files["inputs.jsonl"].open(), files["answers.jsonl"].open(), strict=True):
        given, answer = json.loads(given), json.loads(answer)
        assert given["id"] == answer["id"]
        parent, open_block = given["genesis"], None
        for block, allowed in zip(given["blocks"], answer["blocks"], strict=True):
            blob = block["blob"] or {"target": 0, "max": 0, "fraction": 0}
            lines.append(f"{FORKS.index(block['fork'])} {blob['target']} {blob['max']} {blob['fraction']} {parent[2:]} {block['rlp'][2:]}")
            size += len(lines[-1])
            want.append([answer["test"], allowed, None])
            if allowed is None:
                parent = header(block["rlp"])
                if open_block:
                    open_block[2] = named_parent(parent)
                open_block = want[-1]
        if open_block:
            open_block[2] = answer["head"][2:]
        if size > 1 << 26:
            flush()
            size = 0
flush()
print(json.dumps({"counts": {", ".join(key): counts[key] for key in sorted(counts)}, "wrong": wrong[:20]}, indent=1))
sys.exit(bool(wrong))
