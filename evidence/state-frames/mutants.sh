#!/usr/bin/env bash
# Each deliberate fault must fail the Blood VM tests. The unchanged copy must pass.
# Usage: mutants.sh NEW_DIR, with Blood 0.0.21 on PATH. The checkout is not changed.
# Runs one job for every two processors. Set MUTANT_JOBS to change that.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 1 ]] || { echo 'Usage: mutants.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"; out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo 'Use a new or empty directory' >&2; exit 2; }
export BLOOD_NO_VERDICT_CACHE=1
jobs=${MUTANT_JOBS:-$(( ($(nproc) + 1) / 2 ))}
try() { while (( $(jobs -rp | wc -l) >= jobs )); do wait -n || true; done; run_one "$@" & }
run_one() { # NAME WANT_FAILURE FILE OLD NEW
  local d=$out/$1 log=$out/$1.log code=0
  mkdir "$d"; cp -r core workspace.blood "$d/"
  python3 - "$d/core/bevm/$3" "$4" "$5" <<'P'
import sys
path, old, new = sys.argv[1:]
text = open(path, encoding="utf8").read()
if text.count(old) != 1: sys.exit(f"{path}: expected one match for {old!r}")
open(path, "w", encoding="utf8").write(text.replace(old, new))
P
  (cd "$d" && BLOOD_JOBS=2 BLOOD_DB="$out/$1.store" BLOOD_OBJ_CACHE="$out/$1.objs" blood test --engine vm) > "$log" 2>&1 || code=$?
  local line; line=$(grep -o 'executed=.*' "$log" | tail -1 || true)
  if [[ $2 == yes && $code != 0 && $line =~ failed=[1-9] && $line == *refused=0* ]] || [[ $2 == no && $code == 0 && $line == *failed=0*refused=0* ]]; then
    echo "ok $1: $line" | tee "$out/$1.ok"
  else echo "UNEXPECTED $1: exit $code $line"; fi
}
o=state_ops.blood s=state.blood
try control no $o 'COLD_SLOT_GAS: u64 = 2100' 'COLD_SLOT_GAS: u64 = 2100'
try mask96 yes $o 'Word { a: 0, b: w.b & 0xffffffff, c: w.c, d: w.d }' 'Word { a: 0, b: 0, c: w.c & 0xffffffff, d: w.d }'
try sentry yes $o 'f.gas <= SSTORE_SENTRY' 'f.gas < SSTORE_SENTRY'
try cold_slot yes $o 'COLD_SLOT_GAS: u64 = 2100' 'COLD_SLOT_GAS: u64 = 2099'
try refund_reset yes $o '19900' '20000'
try static_tstore yes $o 'op == 0x55 || op == 0x5d || op >= 0xa0' 'op == 0x55 || op >= 0xa0'
try original yes $s 'Slot { original: slot.original, current: value }' 'Slot { original: value, current: value }'
try keep_log yes $s '.Log => s.logs.truncate(s.logs.len() - 1)' '.Log => {}'
try no_rollback yes execution.blood 'if keep { s.release(mark)? } else { s.rollback(mark)? }' 's.release(mark)?'
try keep_revert yes execution.blood '.Stop | .Return' '.Stop | .Return | .Revert'
try stale_mark yes $s 'if open == 0 || s.marks[open - 1].id != c.id' 'if open == 0'
try reused_id yes $s '    s.next_id += 1' '    s.next_id += 0'
try end_keeps_marks yes $s '    s.marks.clear()' ''
try hash_zero yes env.blood '    fail Halt.Unsupported { op: 0x40 }' '    Word.of(0)'
wait
# A fault that never reported also fails here.
passed=$(find "$out" -maxdepth 1 -name '*.ok' | wc -l)
echo "$passed/14 as expected"
[[ $passed == 14 ]]
