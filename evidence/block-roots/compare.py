"""Compare what host.blood computes with official data. Exit 1 if anything differs or is not computed.

compare.py blocks ARCHIVE HOST            every valid block since Paris, against its header
compare.py states CORPUS STDERR HOST      the ROOT lines of host.blood --native, against the published state roots
"""
import collections
import json
import re
import subprocess
import sys
import tarfile

OLDER = re.compile("for_(frontier|homestead|tangerine|spurious|byzantium|constantinople|istanbul|berlin|london)")


def files(archive, kind):
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            path = member.name.split("/")
            if member.isfile() and len(path) > 3 and path[1] == kind and not OLDER.match(path[2]):
                yield json.loads(tar.extractfile(member).read())


def item(data, at):
    """(is a list, start of the payload, end) of the RLP item at `at`."""
    first = data[at]
    if first < 0x80:
        return False, at, at + 1
    is_list, size = first >= 0xC0, first & 0x3F
    if size < 56:
        return is_list, at + 1, at + 1 + size
    start = at + 1 + size - 55
    return is_list, start, start + int.from_bytes(data[at + 1:start], "big")


def items(data, at):
    _, at, end = item(data, at)
    out = []
    while at < end:
        out.append((at, *item(data, at)))
        at = out[-1][3]
    return out


def blocks(archive, host):
    requests = {}  # By block hash, from the Engine API form of the same tests.
    for tests in files(archive, "blockchain_tests_engine"):
        for test in tests.values():
            for payload in test["engineNewPayloads"]:
                # A payload that must be refused can name a valid block and carry other requests.
                if len(payload["params"]) > 3 and "validationError" not in payload:
                    requests[payload["params"][0]["blockHash"]] = tuple(payload["params"][3])
    counts, wrong, lines, want = collections.Counter(), [], [], []

    def flush():
        done = subprocess.run([host], input="\n".join(lines).encode(), stdout=subprocess.PIPE, check=True)
        rows = done.stdout.decode().splitlines()
        assert len(rows) == len(want)
        for row, (name, header) in zip(rows, want):
            for (what, expected), got in zip(header, row.split(" "), strict=True):
                if expected is None:
                    counts[what, "not published"] += 1
                    continue
                counts[what, "equal" if "0x" + got == expected else "different"] += 1
                if "0x" + got != expected:
                    wrong.append((what, name))
        lines.clear()
        want.clear()

    for tests in files(archive, "blockchain_tests"):
        for name, test in tests.items():
            for block in test["blocks"]:
                if "expectException" in block:
                    counts["blocks", "invalid, left out"] += 1
                    continue
                counts["blocks", "valid"] += 1
                raw, header = bytes.fromhex(block["rlp"][2:]), block["blockHeader"]
                body = items(raw, 0)
                transactions = items(raw, body[1][0])
                for start, is_list, payload, end in transactions:
                    lines.append("X " + raw[start if is_list else payload:end].hex())
                if len(body) > 3:
                    lines += ["W " + raw[start:end].hex() for start, _, _, end in items(raw, body[3][0])]
                receipts = block.get("receipts", [])
                for r in receipts:
                    lines.append(f"R {r['type'][2:]} {r['cumulativeGasUsed'][2:]} {int(r['status'])}")
                    for log in r["logs"]:
                        lines.append(" ".join(["L", log["address"][2:], log["data"][2:], *(t[2:] for t in log["topics"])]))
                published = len(receipts) == len(transactions)
                counts["blocks", "with a receipt"] += bool(receipts)
                counts["blocks", "with a log"] += any(r["logs"] for r in receipts)
                counts["blocks", "with a withdrawal"] += bool(block.get("withdrawals"))
                asked = requests.get(header["hash"])
                counts["blocks", "with a request"] += bool(asked)
                lines += ["Q " + r[2:] for r in asked or ()]
                lines.append("E")
                want.append((name, (
                    ("transactions root", header["transactionsTrie"]),
                    ("withdrawals root", header.get("withdrawalsRoot")),
                    ("receipts root", header["receiptTrie"] if published else None),
                    ("logs bloom", header["bloom"] if published else None),
                    ("requests hash", header.get("requestsHash") if asked is not None else None))))
                counts["requests hash", "in the header"] += "requestsHash" in header
        if sum(map(len, lines)) > 1 << 26:
            flush()
    flush()
    return counts, wrong


def whole(text):
    """The hex of a quantity, as whole bytes."""
    return text[2:].rjust(len(text) - 2 + len(text) % 2, "0")


def states(corpus, log, host):
    expected = {row["id"]: row for row in map(json.loads, open(corpus + "/oracle.jsonl"))}
    counts, wrong, seen, lines = collections.Counter(), [], {}, []
    for line in open(log):
        if line.startswith("ROOT "):
            _, name, got = line.rstrip("\n").split(" ", 2)
            seen.setdefault(name, set()).add("0x" + got)
    # The decoder refuses some transactions, so the engine never has their state. The host loads it here instead.
    early = expected.keys() - seen.keys()
    for row in map(json.loads, open(corpus + "/inputs.jsonl")):
        if row["id"] in early:
            for address, a in row["pre"].items():
                lines.append(f"A {address[2:]} {whole(a['nonce'])} {whole(a['balance'])} {a['code'][2:]}")
                lines += [f"S {address[2:]} {whole(k)} {whole(v)}" for k, v in a["storage"].items()]
            lines.append("P " + row["id"])
    for line in subprocess.run([host], input="\n".join(lines).encode(), stdout=subprocess.PIPE, check=True).stdout.decode().splitlines():
        _, name, got = line.split(" ", 2)
        seen[name] = {"0x" + got}
    for name, row in expected.items():
        same = seen.pop(name, None) == {row["stateRoot"]}
        kind = "accepted" if not row["exception"] else "refused by the decoder" if name in early else "refused by the engine"
        counts[kind, "equal" if same else "different"] += 1
        if not same:
            wrong.append(name)
    return counts, wrong + list(seen)


counts, wrong = {"blocks": blocks, "states": states}[sys.argv[1]](*sys.argv[2:])
print(json.dumps({"counts": {", ".join(key): counts[key] for key in sorted(counts)}, "wrong": wrong[:20]}, indent=1))
sys.exit(bool(wrong))
