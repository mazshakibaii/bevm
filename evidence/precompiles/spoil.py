#!/usr/bin/env python3
"""A negative control: the real backend with every completed answer spoiled. Usage: spoil.py KIND BACKEND

KIND: output flips one bit of a nonempty output, gas charges one less, halted finishes a halted call with gas 0.
"""
import json
import subprocess
import sys

kind, backend = sys.argv[1:]
if kind not in ("output", "gas", "halted"):
    sys.exit("KIND must be output, gas or halted")
done = subprocess.run([backend], stdin=sys.stdin.buffer, stdout=subprocess.PIPE, check=True)
for line in done.stdout.splitlines():
    row = json.loads(line)
    if row["status"] == "done":
        if kind == "output" and len(row["output"]) > 2:
            row["output"] = row["output"][:-1] + format(int(row["output"][-1], 16) ^ 1, "x")
        if kind == "gas" and row["gasUsed"]:
            row["gasUsed"] -= 1
    elif row["status"] == "halted" and kind == "halted":
        row = {"id": row["id"], "status": "done", "gasUsed": 0, "output": "0x"}
    print(json.dumps(row, separators=(",", ":")))
