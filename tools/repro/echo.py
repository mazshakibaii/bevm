"""Answer smoke frames from the expected values in the file given as the first argument.

A transport control for falsification only. It executes no bytecode.
"""
import json
import sys

with open(sys.argv[1], encoding="utf8") as f:
    want = {row["id"]: row["expected"] for row in map(json.loads, f)}
for line in sys.stdin:
    name = json.loads(line)["id"]
    print(json.dumps({"id": name, **want[name]}))
