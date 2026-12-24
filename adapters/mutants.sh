#!/usr/bin/env bash
# Break the Blood engine three ways and require the comparison to name the first wrong step.
# Usage: mutants.sh REVM_FRAME NEW_DIR. Run replay.sh first. The working tree is not changed.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 2 && -x "$1" ]] || { echo 'Usage: mutants.sh REVM_FRAME NEW_DIR' >&2; exit 2; }
revm=$(realpath "$1")
mkdir -p "$2"
out=$(realpath "$2")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
. adapters/blood-env.sh

mutant() { # name, sed expression
  local dir=$out/$1
  mkdir -p "$dir/core"
  cp workspace.blood "$dir/"
  cp -r core/bevm "$dir/core/"
  sed -i "$2" "$dir/core/bevm/frame.blood"
  ! cmp -s core/bevm/frame.blood "$dir/core/bevm/frame.blood" || { echo "$1 changed nothing"; return 1; }
  (
    cd "$dir"
    blood_env "$dir"
    "$blood" build bevm.cli.main --release -o "$dir/frame"
  ) > "$dir/build.log" 2>&1 || { cat "$dir/build.log"; return 1; }
  echo "## $1: $2"
  diverges "$dir/frame" adapters/frames.jsonl
}
diverges() { # engine, frames
  local code=0
  python3 -B adapters/compare.py "$1" "$revm" "$2" --quiet || code=$?
  echo "exit $code, expected 1"
  [[ $code == 1 ]]
}
# The return tail's PUSH0 costs 3. CLZ is live before Osaka. MSTORE swaps its two low limbs.
mutant push0-gas 's/f.charge(2)?/f.charge(3)?/' > "$out/1.log" & a=$!
mutant clz-prague 's/op == 0x1e \&\& fork == Fork.Osaka {/op == 0x1e {/' > "$out/2.log" & b=$!
mutant mstore-limbs 's/at + 16, value.c/at + 16, value.d/; s/at + 24, value.d/at + 24, value.c/' > "$out/3.log" & c=$!
bad=0
wait "$a" || bad=1
wait "$b" || bad=1
wait "$c" || bad=1
cat "$out"/[123].log
# DUP1 is unsupported, so the kit cannot see the wrong gas before it. The step comparison must.
echo '## push0-gas before a known gap: PUSH0 DUP1'
echo '{"id":"early","fork":"Osaka","code":"0x5f80","gas":100}' > "$out/early.jsonl"
diverges "$out/push0-gas/frame" "$out/early.jsonl" || bad=1
exit "$bad"
