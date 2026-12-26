#!/usr/bin/env python3
"""Compare the `counts` lines of the two programs by rule.md: compare.py BEVM REVM. Exit 1 if any case differs."""
from collections import Counter
import sys

NAMES = ["steps", "hash", "state gas", "starts", "ends", "logs", "selfdestructs"]
ours, theirs = ([line.split() for line in open(path)] for path in sys.argv[1:3])
if [r[0] for r in ours] != [r[0] for r in theirs] or len({r[0] for r in ours}) != len(ours):
    sys.exit("The two files do not list the same cases in the same order")
traced = sum(r[1] != "0" for r in ours)
print(f"{len(ours)} cases, {traced} with instructions, {sum(int(r[1]) for r in ours)} instructions,",
      ", ".join(f"{sum(int(r[i]) for r in ours)} {NAMES[i - 1]}" for i in (4, 5, 6, 7)))
print("starts without an end:", sum(r[4] != r[5] for r in ours))
found = Counter()
for a, b in zip(ours, theirs):
    different = tuple(n for n, x, y in zip(NAMES, a[1:], b[1:]) if x != y)
    if different:
        found[different] += 1
        print("DIFFERS", a[0], *(f"{n}: {x} {y}" for n, x, y in zip(NAMES, a[1:], b[1:]) if x != y and n not in ("hash", "state gas")), different)
print("cases that differ:", sum(found.values()), dict(found))
sys.exit(bool(found))
