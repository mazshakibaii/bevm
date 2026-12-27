#!/usr/bin/env bash
# Count what one timed call does, with Valgrind. These are not times. Usage: counts.sh BUILD_DIR NEW_DIR SIZE...
# BUILD_DIR is that of build.sh. Prints a row for each call: instructions, Keccak-256 hashes and buffers freed inside the call.
set -euo pipefail
[[ $# -gt 2 ]] || { echo 'Usage: counts.sh BUILD_DIR NEW_DIR SIZE...' >&2; exit 2; }
program=$(realpath "$1/state-tree-names")
mkdir "$2"
out=$(realpath "$2")
shift 2
printf '%10s  %-20s %15s %10s %10s\n' accounts call instructions hashes freed
for size; do
  # The timer reads the clock before and after a call, so the dump at the second reading holds what the timer sees and no more. The last
  # one of each call is the block that the program times.
  valgrind --tool=callgrind --callgrind-out-file="$out/$size" --dump-before='clock_gettime*' "$program" 1 "$size" > "$out/$size.json" 2> "$out/$size.log"
  python3 -I - "$out" "$size" <<'P'
from pathlib import Path
import re
import sys

last, parts = {}, Path(sys.argv[1]).glob(sys.argv[2] + ".[0-9]*")
for path in sorted(parts, key=lambda p: int(p.suffix[1:])):
    text = path.read_text()
    for call in ("on_state", "on_tree"):
        if f"state_tree.{call}$" in text:
            last[call] = text
for call, name in (("on_state", "run_block"), ("on_tree", "run_block_on_tree")):
    names, caller, callee, count = {}, "", "", {"hashes": 0, "freed": 0}
    for line in last[call].splitlines():
        if named := re.match(r"(c?fn)=(\(\d+\))(?: (.+))?", line):
            kind, number, text = named.groups()
            names[number] = text or names[number]
            if kind == "fn":
                caller = names[number]
            else:
                callee = names[number]
        elif line.startswith("calls="):
            n = int(line[6:].split()[0])
            if "$std.crypto.keccak256$" in callee:
                count["hashes"] += n
            elif "eth_trie.hs_eight$" in callee:
                count["hashes"] += 8 * n
            elif re.search(r"\$std\.rt\.\w*free", callee) and "$std.rt." not in caller:
                count["freed"] += n
    total = int(re.search(r"^(?:summary|totals): (\d+)", last[call], re.M)[1])
    print(f"{int(sys.argv[2]):10,}  {name:20} {total:15,} {count['hashes']:10,} {count['freed']:10,}")
P
done
