#!/usr/bin/env python3
"""Compare state-reference with released EELS state fixtures.

usage: python3 -I corpus.py <state-reference> <directory of state_tests/for_osaka> [workers]
Sends only id, fork, env, pre and txbytes. Expected values come from post.state and post.receipt.
Exits 1 on any difference, unsupported or error result. Nothing is skipped.
"""
import collections, concurrent.futures, json, pathlib, re, subprocess, sys

exe, root = sys.argv[1], pathlib.Path(sys.argv[2])
workers = int(sys.argv[3]) if len(sys.argv) > 3 else 4


def num(s):
    return int(s, 16)


def state(alloc):
    return {a.lower(): (num(x["nonce"]), num(x["balance"]), x["code"].lower(),
                        {num(k): num(v) for k, v in x["storage"].items() if num(v)})
            for a, x in alloc.items()}


def logs(items):
    return [(l["address"].lower(), [t.lower() for t in l["topics"]], l["data"].lower()) for l in items]


def compare(want, got):
    if got["status"] in ("unsupported", "error"):
        return got["status"]
    if "expectException" in want:
        return "ok-invalid" if got["status"] == "invalid" else "accepted-but-expected-invalid"
    if got["status"] != "accepted":
        return "invalid-but-expected-accepted"
    r = want["receipt"]
    bad = [name for name, same in (
        ("gas", num(r["cumulativeGasUsed"]) == got["gasUsed"]), ("success", r["status"] == got["success"]),
        ("logs", logs(r["logs"]) == logs(got["logs"])), ("state", state(want["state"]) == state(got["post"]))) if not same]
    return "differs:" + ",".join(bad) if bad else "ok-accepted"


def shard(paths):
    sent, wants = [], []
    for p in paths:
        for name, t in json.loads(p.read_bytes()).items():
            for fork, posts in t["post"].items():
                for want in posts:
                    sent.append(json.dumps({"id": str(len(sent)), "fork": fork, "env": t["env"], "pre": t["pre"],
                                            "txbytes": want["txbytes"]}))
                    wants.append((name, want))
    if not sent:
        return []
    run = subprocess.run([exe], input="\n".join(sent) + "\n", capture_output=True, text=True, check=True)
    got = [json.loads(l) for l in run.stdout.splitlines()]
    assert [g["id"] for g in got] == [str(i) for i in range(len(sent))], "lost or reordered results"
    return [(compare(want, g), name, want.get("expectException"), g.get("reason")) for (name, want), g in zip(wants, got)]


paths = sorted(root.rglob("*.json"))
with concurrent.futures.ProcessPoolExecutor(workers) as pool:
    rows = [r for part in pool.map(shard, [paths[i::workers * 4] for i in range(workers * 4)]) for r in part]
rows.sort(key=lambda r: r[1])
for r in rows:
    if not r[0].startswith("ok-"):
        print(*r, sep=" | ")
pairs = collections.Counter((r[2], re.sub(r"\d+", "N", r[3].split(":")[0])) for r in rows if r[0] == "ok-invalid")
for (want, reason), n in sorted(pairs.items()):
    print(f"reason {n:4} {want} <- {reason}")
print(json.dumps({"files": len(paths), "cases": len(rows), **collections.Counter(r[0] for r in rows)}))
sys.exit(not rows or any(not r[0].startswith("ok-") for r in rows))
