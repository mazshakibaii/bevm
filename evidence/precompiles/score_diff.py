#!/usr/bin/env python3
"""Compare two corpus_score.py results files case by case. Usage: score_diff.py BASE NEW

NEW may be a filtered run. Exit 0 when nothing got worse, 1 when a pass was lost or any case in NEW fails, errors,
crashes or times out, 2 when the files cannot be compared. `unsupported` that stays unsupported is not a failure.
"""
from collections import Counter
import json
import sys


def read(path):
    with open(path) as file:
        rows = [json.loads(line) for line in file]
    out = {r["caseId"]: r for r in rows}
    if not rows or len(out) != len(rows):
        raise ValueError(f"{path} is empty or repeats a case")
    return out


def label(row):
    return " ".join([row["status"], *([str(row["class"])] if row["status"] not in ("pass", "unsupported") else [])])


def main(base, new):
    old, now = read(base), read(new)
    for i, row in now.items():
        if i not in old or old[i]["key"] != row["key"]:
            raise ValueError(f"{base} has no case {i} with the same key")
    print(f"{len(now)} of {len(old)} cases compared")
    for (a, b), n in sorted(Counter((label(old[i]), label(r)) for i, r in now.items()).items()):
        print(f"{n:6} {a} -> {b}")
    print("still unsupported:")
    for reason, n in Counter(str(r["actual"]) for r in now.values() if r["status"] == "unsupported").most_common():
        print(f"{n:6} {reason}")
    bad = [i for i, r in now.items() if r["status"] not in ("pass", "unsupported") or old[i]["status"] == "pass" != r["status"]]
    for i in bad:
        print("STOP", i, label(old[i]), "->", label(now[i]), str(now[i].get("actual"))[:200])
    return 1 if bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main(*sys.argv[1:]))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
