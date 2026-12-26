#!/usr/bin/env bash
# Test one built standalone executable, then replay every frozen Osaka and Amsterdam case with it.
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
declare -A folder=([osaka]=corpus29 [amsterdam]=amsterdam)
score() { # CORPUS NAME ENGINE [FILTER...]. The time limit is for each batch, whatever its size.
  local corpus=$1 name=$2 engine=$3; shift 3
  python3 -B adapters/state/corpus_score.py "$S/${folder[$corpus]}" --pins "evidence/$corpus-corpus/summary.json" --engine "$engine" \
    --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --batch 512 --jobs $((($(nproc) + 1) / 2)) --timeout 120 \
    --out "$out/$name.jsonl" --summary "$out/$name.json" "$@"
}
# The smoke tests and the two corpora share nothing, so they run side by side. Most of the time goes to starting programs, so the batches are large.
score osaka full "$engine" > "$out/full.log" 2>&1 & osaka=$!
score amsterdam amsterdam "$engine" > "$out/amsterdam.log" 2>&1 & amsterdam=$!
trap 'pkill -P "$osaka,$amsterdam" || :' EXIT
BEVM_SIGNED=$binary STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka \
  python3 -B -m unittest -v standalone.tests.test_signed > "$out/tests.log" 2>&1 || { tail -60 "$out/tests.log" >&2; exit 1; }
ran=$(sed -nE 's/^Ran ([1-9][0-9]*) tests? in .*/\1/p' "$out/tests.log")
[[ -n $ran && $(tail -1 "$out/tests.log") == OK ]] || { echo 'A test was skipped' >&2; tail -5 "$out/tests.log" >&2; exit 1; }
wait "$osaka" || { tail -40 "$out/full.log" >&2; exit 1; }
wait "$amsterdam" || { tail -40 "$out/amsterdam.log" >&2; exit 1; }
trap - EXIT

# A spoiled reply must fail its case for that cause. Otherwise the scorer would pass anything.
control() { # CORPUS KIND CASE WANT
  local code=0
  score "$1" "control-$1-$2" "python3 -B adapters/state/corpus_fault.py $2 $3 $engine" --key "$3" > /dev/null || code=$?
  # Exit 1 is a scored failure. 2 would mean that nothing was scored.
  [[ $code = 1 ]] && grep -qF "$4" "$out/control-$1-$2.jsonl" || { echo "Control $2 of $1 was not caught" >&2; exit 1; }
}
pids=()
for corpus in osaka amsterdam; do
  read -r accepted invalid < <(python3 -I -B -c 'import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])]
print(*(next(r["caseId"] for r in rows if r["expect"] == kind) for kind in ("accepted", "invalid")))' "$S/${folder[$corpus]}/manifest.jsonl")
  control $corpus gas "$accepted" '"class": "gas-used"' & pids+=($!)
  control $corpus post "$accepted" '"class": "state-root"' & pids+=($!)
  control $corpus unsupported "$invalid" '"status": "unsupported"' & pids+=($!)
  control $corpus crash "$accepted" '"status": "crash"' & pids+=($!)
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
((!failed)) || exit 1

python3 -I -B - "$out" <<'PY'
import json, sys
problems = []
for name, accepted, invalid in (("full", 13849, 815), ("amsterdam", 15872, 1035)):
    got, cases = json.load(open(f"{sys.argv[1]}/{name}.json")), accepted + invalid
    want = {"manifestCases": cases, "selected": cases, "status": {"pass": cases}, "class": {}, "faults": [], "unreproducedFaults": 0,
            "expect": {"accepted": {"pass": accepted}, "invalid": {"pass": invalid}}}
    problems += [f"{name} {k}: {got.get(k)}, need {v}" for k, v in want.items() if got.get(k) != v]
sys.exit("\n".join(problems) or None)
PY
bash $here/trace.sh check "$out/trace" | tee "$out/trace.txt"
echo 'Osaka corpus: 14664/14664 pass, 13849 accepted and 815 invalid. 4 controls caught'
echo 'Amsterdam corpus: 16907/16907 pass, 15872 accepted and 1035 invalid. 4 controls caught'
echo "ok $ran passed"
