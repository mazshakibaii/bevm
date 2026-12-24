#!/usr/bin/env bash
# Build both frame engines from clean state, then run the S03 checks and rewrite the paired traces.
# Usage: replay.sh NEW_DIR. Needs rustc 1.97.1, Clang 18, libLLVM 20.1, jq, curl and Python 3.11+.
# Exits 0 when the S03 cases agree. The full smoke result is printed and saved, and BEVM is expected to fail it.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
[[ $# == 1 ]] || { echo 'Usage: replay.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
[[ $(rustc --version) == 'rustc 1.97.1 '* ]] || { echo 'Need rustc 1.97.1' >&2; exit 2; }
llvm=${BLOOD_LIBLLVM:-$(ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF}')}
[[ -f "$llvm" ]] || { echo 'Need libLLVM 20.1. Run: sudo apt-get install libllvm20' >&2; exit 2; }
grep -q "$(jq -r .revm.commit parity/data/baselines.json)" adapters/revm/Cargo.toml || { echo 'REVM pin differs' >&2; exit 1; }
blood=$(bash tools/blood/install.sh)/blood

build_blood() {
  mkdir "$out/cache" "$out/state"
  export BLOOD_DB="$out/store" XDG_CACHE_HOME="$out/cache" XDG_STATE_HOME="$out/state" BLOOD_OBJ_CACHE="$out/cache/objs"
  export BLOOD_LIBLLVM="$llvm" BLOOD_CC=${BLOOD_CC:-clang-18}
  export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
  unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
  "$blood" check
  "$blood" lint
  "$blood" test --engine vm
  "$blood" test --engine native
  "$blood" build bevm.cli.main --release -o "$out/bevm-frame"
}
build_revm() {
  unset CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET RUSTC_WRAPPER
  export CARGO_HOME="$out/cargo" CARGO_INCREMENTAL=0 CARGO_TARGET_DIR="$out/target"
  # Without remapping the binary depends on the build path. See evidence/S02.
  export RUSTFLAGS="--remap-path-prefix=$root=/bevm --remap-path-prefix=$out/cargo=/cargo"
  cargo build --release --locked --manifest-path adapters/revm/Cargo.toml
  cp "$out/target/release/revm-frame" "$out/revm-frame"
}
build_blood > "$out/blood.log" 2>&1 & a=$!
build_revm > "$out/revm.log" 2>&1 & b=$!
wait "$a" || { tail -40 "$out/blood.log"; exit 1; }
wait "$b" || { tail -40 "$out/revm.log"; exit 1; }
cat "$out/blood.log"
tail -n 1 "$out/revm.log"
(cd "$out" && sha256sum bevm-frame revm-frame)

bevm=$out/bevm-frame revm=$out/revm-frame
echo '## S03 cases'
python3 -B adapters/compare.py "$bevm" "$revm" adapters/frames.jsonl --out "$out/traces.jsonl"
BEVM_FRAME=$bevm REVM_FRAME=$revm python3 -B -m unittest tests/test_frames.py
for engine in bevm revm; do
  echo "## Full kit smoke, $engine"
  code=0
  python3 -B parity/tools/parity.py smoke -- "$out/$engine-frame" > "$out/smoke-$engine.log" 2> "$out/smoke-$engine.err" || code=$?
  tail -n 1 "$out/smoke-$engine.log"
  cat "$out/smoke-$engine.err"
  echo "exit $code"
done
echo '## Smoke inputs, step by step'
python3 -B adapters/compare.py "$bevm" "$revm" parity/data/smoke.jsonl --quiet || echo "exit $?"
