#!/usr/bin/env bash
# Break the Blood engine five ways. Require the recorded number of divergent S03 and kit smoke frames for each.
# Usage: mutants.sh REVM_FRAME NEW_DIR. Run replay.sh first. The working tree is not changed.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 2 && -x "$1" ]] || { echo 'Usage: mutants.sh REVM_FRAME NEW_DIR' >&2; exit 2; }
revm=$(realpath "$1")
mkdir -p "$2"
out=$(realpath "$2")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
. adapters/blood-env.sh

mutant() { # name, file, sed expression, S03 divergences, smoke divergences
  local dir=$out/$1
  mkdir -p "$dir/core"
  cp workspace.blood "$dir/"
  cp -r core/bevm core/bevm_frame "$dir/core/"
  sed -i "$3" "$dir/core/bevm/$2"
  ! cmp -s "core/bevm/$2" "$dir/core/bevm/$2" || { echo "$1 changed nothing"; return 1; }
  (
    cd "$dir"
    blood_env "$dir.blood"
    "$blood" build bevm_frame.cli.main --release -o "$dir/frame"
  ) > "$dir/build.log" 2>&1 || { cat "$dir/build.log"; return 1; }
  echo "## $1: $2: $3"
  diverges "$dir/frame" adapters/frames.jsonl "$4" && diverges "$dir/frame" parity/data/smoke.jsonl "$5"
}
diverges() { # engine, frames, expected divergences
  local code=0 want=$(($3 > 0)) count
  python3 -B adapters/compare.py "$1" "$revm" "$2" --quiet > "$1.out" || code=$?
  count=$(grep -c ' first divergence ' "$1.out" || true)
  grep -m 3 ' first divergence ' "$1.out" || true
  tail -n 1 "$1.out"
  echo "$2: exit $code, expected $want. $count diverge, expected $3"
  [[ $code == "$want" && $count == "$3" ]]
}
# The return tail's PUSH0 costs 3. CLZ is live before Osaka. MSTORE swaps its two low limbs. PUSH data counts as code.
# DUP7 copies the word above its own on the fast path only, which no trace shows.
mutant push0-gas frame.blood 's/f.charge(2)?/f.charge(3)?/' 8 86 > "$out/1.log" & a=$!
mutant clz-prague frame.blood 's/op == 0x1e \&\& fork >= Fork.Osaka {/op == 0x1e {/' 1 0 > "$out/2.log" & b=$!
mutant mstore-limbs frame.blood 's/at + 16, value.c/at + 16, value.d/; s/at + 24, value.d/at + 24, value.c/' 3 74 \
  > "$out/3.log" & c=$!
mutant push-data-jump flow.blood 's/i += 1 + flow_push_size(op)/i += 1/' 0 1 > "$out/4.log" & d=$!
mutant fast-dup7 run.blood 's/r.dup(mut below, (op - 0x80).to_u64())/r.dup(mut below, if op == 0x86 { 5 } else { (op - 0x80).to_u64() })/' 0 2 \
  > "$out/5.log" & e=$!
bad=0
for job in "$a" "$b" "$c" "$d" "$e"; do wait "$job" || bad=1; done
cat "$out"/[12345].log
# SLOAD has no host, so the kit cannot see the wrong gas before it. The step comparison must.
echo '## push0-gas before a known gap: PUSH0 SLOAD'
echo '{"id":"early","fork":"Osaka","code":"0x5f54","gas":100}' > "$out/early.jsonl"
diverges "$out/push0-gas/frame" "$out/early.jsonl" 1 || bad=1
exit "$bad"
