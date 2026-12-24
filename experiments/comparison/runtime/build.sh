#!/usr/bin/env bash
# Build the unchanged S05 batch adapters on the current engine, plus one wrong BEVM. Usage: build.sh NEW_DIR
# Flags match experiments/bench/build.sh. That script copies only part of core/, so its lint step now fails on
# exports used elsewhere. This one copies all of core/ and runs independent steps side by side. Works offline.
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
mkdir -p "$1"
out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo "Use an empty directory: $out" >&2; exit 2; }
[[ $(rustc --version) == 'rustc 1.97.1 '* ]] || { echo 'Need rustc 1.97.1' >&2; exit 2; }
cargo_home=$(realpath "${CARGO_CACHE:-$HOME/.cargo}")
. adapters/blood-env.sh

copy() { # step
  mkdir "$out/$1"
  cp -r workspace.blood core "$out/$1/"
  cp -r adapters/bench/blood "$out/$1/core/bench"
  cd "$out/$1"
  blood_env "$out/$1"
}
good() { copy good; "$blood" check; "$blood" build bench.cli.main --release -o "$out/bevm-bench"; }
lint() { copy lint; "$blood" lint; }
unit() { copy unit; "$blood" test core/bench --engine native; "$blood" test core/bevm --engine native; }
wrong() {
  copy wrong
  sed -i 's/f.charge(2)?/f.charge(3)?/' core/bevm/frame.blood
  ! cmp -s core/bevm/frame.blood "$root/core/bevm/frame.blood"
  "$blood" build bench.cli.main --release -o "$out/bevm-wrong"
}
revm() {
  unset CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET RUSTC_WRAPPER
  export CARGO_HOME="$cargo_home" CARGO_INCREMENTAL=0 CARGO_TARGET_DIR="$out/target" CARGO_NET_OFFLINE=true
  export RUSTFLAGS="-C target-cpu=x86-64-v3 -C overflow-checks=on --remap-path-prefix=$root=/bevm --remap-path-prefix=$cargo_home=/cargo"
  cargo test --release --locked --manifest-path adapters/bench/revm/Cargo.toml
  cargo build --release --locked --manifest-path adapters/bench/revm/Cargo.toml
  cp "$out/target/release/revm-bench" "$out/revm-bench"
}
declare -A job
for step in good lint unit wrong revm; do
  (set -e; "$step") > "$out/$step.log" 2>&1 & job[$step]=$!
done
bad=0
for step in "${!job[@]}"; do
  wait "${job[$step]}" && echo "ok $step" || { echo "FAILED $step"; tail -20 "$out/$step.log"; bad=1; }
done
[[ $bad == 0 ]] || exit 1
(cd "$out" && sha256sum bevm-bench revm-bench bevm-wrong | tee SHA256SUMS)
