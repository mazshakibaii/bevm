#!/usr/bin/env bash
# Test one built standalone executable, then replay every frozen case of every fork from Frontier to Amsterdam with it.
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
declare -A folder pins
while read -r name dir record; do folder[$name]=$dir pins[$name]=$record names+=("$name"); done < <(python3 -I -B tools/release/standalone_check.py)
score() { # CORPUS NAME ENGINE [FILTER...]. The time limit is for each batch, whatever its size.
  local corpus=$1 name=$2 engine=$3; shift 3
  python3 -B adapters/state/corpus_score.py "$S/${folder[$corpus]}" --pins "${pins[$corpus]}" --engine "$engine" \
    --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --batch 512 --jobs $((($(nproc) + 1) / 2)) --timeout 120 \
    --out "$out/$name.jsonl" --summary "$out/$name.json" "$@"
}
# Two corpora at a time, each with half of the CPUs. Most of the time goes to starting programs, so the batches are large.
# Its exit status says nothing, because standalone_check.py reads the results of each corpus and refuses if any is missing.
replay() {
  local name began=$SECONDS
  for name in "${names[@]}"; do
    while (($(jobs -rp | wc -l) >= 2)); do wait -n || :; done
    { score "$name" "$name" "$engine" || :; echo "$name ended after $((SECONDS - began)) s"; } > "$out/$name.log" 2>&1 &
  done
  wait
}
# The smoke tests share nothing with the corpora, so they run beside them. The replay has its own process group, so that the trap ends all of it.
set -m; replay & replay=$!; set +m
trap 'kill -- "-$replay" 2> /dev/null || :' EXIT
BEVM_SIGNED=$binary STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka \
  python3 -B -m unittest -v standalone.tests.test_signed > "$out/tests.log" 2>&1 || { tail -60 "$out/tests.log" >&2; exit 1; }
ran=$(sed -nE 's/^Ran ([1-9][0-9]*) tests? in .*/\1/p' "$out/tests.log")
[[ -n $ran && $(tail -1 "$out/tests.log") == OK ]] || { echo 'A test was skipped' >&2; tail -5 "$out/tests.log" >&2; exit 1; }
wait "$replay"
trap - EXIT
python3 -I -B tools/release/standalone_check.py "$out" "$S" || { grep '^ERROR' "$out"/*.log >&2 || :; exit 1; }

# A spoiled reply must fail its case for that cause. Otherwise the scorer would pass anything.
control() { # CORPUS KIND CASE WANT
  local code=0
  score "$1" "control-$1-$2" "python3 -B adapters/state/corpus_fault.py $2 $3 $engine" --key "$3" > /dev/null || code=$?
  # Exit 1 is a scored failure. 2 would mean that nothing was scored.
  [[ $code = 1 ]] && grep -qF "$4" "$out/control-$1-$2.jsonl" || { echo "Control $2 of $1 was not caught" >&2; exit 1; }
}
# The scorer is the same for every fork, so Frontier stands for all before Osaka.
pids=()
for corpus in osaka amsterdam frontier; do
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

bash $here/trace.sh check "$out/trace" | tee "$out/trace.txt"
echo 'Osaka, Amsterdam and Frontier: 4 controls each caught'
echo "ok $ran passed"
