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
c=calls.blood g=call_gas.blood
try control no $c 'CALL_DEPTH_LIMIT: u64 = 1024' 'CALL_DEPTH_LIMIT: u64 = 1024'
try no_rollback yes $c 's.release(mark)? } else { s.rollback(mark)? }' 's.release(mark)? } else { s.release(mark)? }'
try unsupported_is_failure yes $c 'if halt is .Unsupported { op: _ } {' 'if halt is .Unsupported { op: _ } && suspended.is_empty() {'
try depth_1025 yes $c 'depth >= CALL_DEPTH_LIMIT' 'depth > CALL_DEPTH_LIMIT'
try gas_kept yes $c '        run.frame.gas += request.gas' ''
try static_lost yes $c 'ctx.is_static || op == 0xfa' 'op == 0xfa'
try stale_returndata yes $c '    run.frame.returndata = []' ''
try limit_early yes $c 'held_bytes(run) > limit' 'held_bytes(run) >= limit'
try held_leak yes $c '                held -= held_bytes(caller)' ''
try stipend yes $g 'CALL_STIPEND: u64 = 2300' 'CALL_STIPEND: u64 = 2299'
try all_gas yes $g 'f.gas - f.gas / 64' 'f.gas'
try new_account yes $g 'NEW_ACCOUNT_GAS: u64 = 25000' 'NEW_ACCOUNT_GAS: u64 = 24999'
wait
# A fault that never reported also fails here.
passed=$(find "$out" -maxdepth 1 -name '*.ok' | wc -l)
echo "$passed/12 as expected"
[[ $passed == 12 ]]
