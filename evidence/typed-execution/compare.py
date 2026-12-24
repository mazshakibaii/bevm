#!/usr/bin/env python3
"""Compare complete Blood and REVM replies for every type 3 and 4 case and every other listed key.

Usage: compare.py CORPUS BASELINE.jsonl CURRENT.jsonl OUT.json REVM -- BLOOD COMMAND...
Selected: transaction types 3 and 4, and cases that pass in CURRENT but not in BASELINE. Unsupported replies are
counted, not compared. For invalid cases only the status is compared, because REVM words its reasons differently.
Exit 1 on any difference. The two result files must hold the same keys.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys


def rows(path):
    with open(path) as f:
        return [json.loads(line) for line in f]


def run(command, cases):
    text = "".join(json.dumps(c) + "\n" for c in cases)
    out = [json.loads(x) for x in subprocess.run(command, input=text, text=True, stdout=subprocess.PIPE, check=True).stdout.splitlines()]
    if [r["id"] for r in out] != [c["id"] for c in cases]:
        raise SystemExit("reply ids do not match")
    return out


def number(text):
    return int(text, 16) if len(text) > 2 else 0


def plain(reply):
    if reply["status"] != "accepted":
        return {"status": reply["status"]}
    post = {a.lower(): (number(x["nonce"]), number(x["balance"]), x["code"].lower(),
                        {number(k): number(v) for k, v in x["storage"].items() if number(v)}) for a, x in reply["post"].items()}
    return {k: reply[k] for k in ("status", "success", "gasUsed", "output", "logs")} | {"post": post}


def main():
    corpus, before, after, out, revm = sys.argv[1:6]
    blood = sys.argv[7:]
    old, new = ({r["key"]: r for r in rows(p)} for p in (before, after))
    if old.keys() != new.keys():
        raise SystemExit("the result files hold different keys")
    fresh = {r["caseId"] for k, r in new.items() if r["status"] == "pass" and old[k]["status"] != "pass"}
    cases = {c["id"]: c for c in rows(Path(corpus) / "inputs.jsonl")}
    kind = lambda c: (lambda b: b if b < 0x80 else 0)(int(c["txbytes"][2:4], 16))
    chosen = [c for i, c in cases.items() if kind(c) in (3, 4) or i in fresh]
    batches = [chosen[i:i + 100] for i in range(0, len(chosen), 100)]
    with ThreadPoolExecutor(3) as pool:
        ours = [r for b in pool.map(lambda b: run(blood, b), batches) for r in b]
        theirs = [r for b in pool.map(lambda b: run([revm], b), batches) for r in b]
    counts, reasons, invalid, different = Counter(), Counter(), Counter(), []
    for case, x, y in zip(chosen, ours, theirs, strict=True):
        name = f"type {kind(case)}"
        if x["status"] == "unsupported":
            counts[f"{name} unsupported"] += 1
            reasons[f"{name}: {x['reason']}"] += 1
            continue
        same = plain(x) == plain(y)
        counts[f"{name} {x['status']} {'equal' if same else 'different'}"] += 1
        if x["status"] == "invalid":
            invalid[f"{name}: {x['reason']}"] += 1
        if not same:
            different.append(case["id"])
    result = {"transitions": Counter(f"{old[k]['status']} -> {new[k]['status']}" for k in new), "selected": len(chosen), "fresh": len(fresh),
              "counts": dict(sorted(counts.items())), "unsupported": dict(reasons.most_common()), "invalid": dict(invalid.most_common()), "different": different}
    Path(out).write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(result, indent=1))
    return bool(different)


if __name__ == "__main__":
    raise SystemExit(main())
