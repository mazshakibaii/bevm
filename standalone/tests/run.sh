#!/usr/bin/env bash
# Test one built standalone executable, then replay every frozen Osaka case with it.
# Each run has no environment and is traced, see trace.sh. Nothing here needs privileges or changes a system setting.
# Usage: S=<prepared dir> bash standalone/tests/run.sh BINARY NEW_DIR
# Python only feeds and scores. Decoding, recovery, execution and precompiles all happen in the executable.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
[[ $# = 2 && -x $1 && ! -e $2 ]] || { echo 'Usage: S=<prepared dir> run.sh BINARY NEW_DIR' >&2; exit 2; }
S=$(realpath -e "${S:?the directory made by tools/evm/prepare.sh}")
binary=$(realpath "$1") out=$(realpath -m "$2") here=standalone/tests
mkdir -p "$out"
sha256sum "$binary" > "$out/binary.sha256"
ldd "$binary" > "$out/linked.txt" 2>&1 || :

engine=$(bash $here/trace.sh command "$binary" "$out/trace")
score() { # NAME ENGINE [FILTER...]
  local name=$1 engine=$2; shift 2
  python3 -B adapters/state/corpus_score.py "$S/corpus29" --engine "$engine" --roots "$S/stateenv/bin/python -B adapters/state/roots.py" \
    --jobs "$(nproc)" --timeout 120 --out "$out/$name.jsonl" --summary "$out/$name.json" "$@"
}
# The smoke tests and the corpus share nothing, so they run side by side.
score full "$engine" > "$out/full.log" 2>&1 &
corpus=$!
trap 'pkill -P "$corpus" || :' EXIT
BEVM_SIGNED=$binary STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka \
  python3 -B -m unittest -v standalone.tests.test_signed > "$out/tests.log" 2>&1 || { tail -60 "$out/tests.log" >&2; exit 1; }
ran=$(sed -nE 's/^Ran ([1-9][0-9]*) tests? in .*/\1/p' "$out/tests.log")
[[ -n $ran && $(tail -1 "$out/tests.log") == OK ]] || { echo 'A test was skipped' >&2; tail -5 "$out/tests.log" >&2; exit 1; }
wait "$corpus" || { tail -40 "$out/full.log" >&2; exit 1; }
trap - EXIT

# A spoiled reply must fail its case for that cause. Otherwise the scorer would pass anything.
read -r accepted invalid < <(python3 -I -B -c 'import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])]
print(*(next(r["caseId"] for r in rows if r["expect"] == kind) for kind in ("accepted", "invalid")))' "$S/corpus29/manifest.jsonl")
control() { # KIND CASE WANT
  local code=0
  score "control-$1" "python3 -B adapters/state/corpus_fault.py $1 $2 $engine" --key "$2" > /dev/null || code=$?
  # Exit 1 is a scored failure. 2 would mean that nothing was scored.
  [[ $code = 1 ]] && grep -qF "$3" "$out/control-$1.jsonl" || { echo "Control $1 was not caught" >&2; exit 1; }
}
pids=()
control gas "$accepted" '"class": "gas-used"' & pids+=($!)
control post "$accepted" '"class": "state-root"' & pids+=($!)
control unsupported "$invalid" '"status": "unsupported"' & pids+=($!)
control crash "$accepted" '"status": "crash"' & pids+=($!)
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
((!failed)) || exit 1

python3 -I -B - "$out/full.json" <<'PY'
import json, sys
got = json.load(open(sys.argv[1]))
want = {"manifestCases": 14664, "selected": 14664, "status": {"pass": 14664}, "class": {}, "faults": [], "unreproducedFaults": 0,
        "expect": {"accepted": {"pass": 13849}, "invalid": {"pass": 815}}}
sys.exit("\n".join(f"{k}: {got.get(k)}, need {v}" for k, v in want.items() if got.get(k) != v) or None)
PY
bash $here/trace.sh check "$out/trace" | tee "$out/trace.txt"
echo 'Osaka corpus: 14664/14664 pass, 13849 accepted and 815 invalid. 4 controls caught'
echo "ok $ran passed"
