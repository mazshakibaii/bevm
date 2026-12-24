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
blood=$(bash tools/blood/install.sh 2>/dev/null)/blood
llvm=${BLOOD_LIBLLVM:-$(ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF}')}

mutant() { # name, sed expression
  local dir=$out/$1 code=0
  mkdir -p "$dir/core" "$dir/cache" "$dir/state"
  cp workspace.blood "$dir/"
  cp -r core/bevm "$dir/core/"
  sed -i "$2" "$dir/core/bevm/frame.blood"
  ! cmp -s core/bevm/frame.blood "$dir/core/bevm/frame.blood" || { echo "$1 changed nothing"; return 1; }
  (
    cd "$dir"
    export BLOOD_DB="$dir/store" XDG_CACHE_HOME="$dir/cache" XDG_STATE_HOME="$dir/state" BLOOD_OBJ_CACHE="$dir/cache/objs"
    export BLOOD_LIBLLVM="$llvm" BLOOD_CC=${BLOOD_CC:-clang-18} BLOOD_JOBS=2
    export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off
    "$blood" build bevm.cli.main --release -o "$dir/frame"
  ) > "$dir/build.log" 2>&1 || { cat "$dir/build.log"; return 1; }
  echo "## $1: $2"
  python3 -B adapters/compare.py "$dir/frame" "$revm" adapters/frames.jsonl --quiet || code=$?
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
exit "$bad"
