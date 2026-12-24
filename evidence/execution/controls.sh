#!/usr/bin/env bash
# Negative controls: alter one Blood reply at a time. The harness must give 15/20 and exit 1 for each.
# Usage: controls.sh TX BEVM_TX ETH_TRIE OSAKA_DIR NEW_OUTPUT_DIR. Needs ~/sprint/txenv and ~/sprint/stateenv.
set -euo pipefail
cd "$(dirname "$0")/../.."
tx=$(realpath "$1") engine=$(realpath "$2") trie=$(realpath "$3") cases=$(realpath "$4") out=$5
mkdir "$out"
cat > "$out/mutate.py" <<'PY'
import json, subprocess, sys
mode = sys.argv[1]
done = subprocess.run(sys.argv[2:], stdin=sys.stdin, capture_output=True, text=True, check=True)
rows = [json.loads(line) for line in done.stdout.splitlines()]
ok = next(r for r in rows if r["status"] == "accepted")
if mode == "gas":
    ok["gasUsed"] += 1
elif mode == "status":
    ok["success"] = not ok["success"]
elif mode == "post":
    account = next(iter(ok["post"].values()))
    account["balance"] = hex(int(account["balance"], 16) + 1)
elif mode == "log":
    next(r for r in rows if r.get("logs"))["logs"][0]["address"] = "0x" + "11" * 20
elif mode == "reason":
    next(r for r in rows if r["status"] == "invalid")["reason"] = "NONCE_IS_MAX"
elif mode == "missing":
    rows.remove(ok)
else:
    sys.exit("unknown mode")
for r in rows:
    print(json.dumps(r))
PY
python=$HOME/sprint/txenv/bin/python
failed=0
for mode in gas status post log reason missing; do
  code=0
  python3 -B adapters/state/harness.py "$cases" \
    --engine "$python -B $out/mutate.py $mode $python -B adapters/state/blood.py --decoder $tx --engine $engine" \
    --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py" --check-roots "$trie" \
    --out "$out/$mode.jsonl" > "$out/$mode.log" 2>&1 || code=$?
  echo "$mode: exit $code, $(head -n 1 "$out/$mode.log")"
  if [ "$code" != 1 ] || ! grep -qx '15/20 pass' "$out/$mode.log"; then failed=1; fi
done
exit "$failed"
