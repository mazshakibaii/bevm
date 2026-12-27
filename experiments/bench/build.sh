#!/usr/bin/env bash
# Build the two S05 batch adapters and one deliberately wrong BEVM, then run their contract tests.
# Usage: build.sh NEW_DIR. Same tools as adapters/replay.sh. Nothing is written to the checkout.
# Do not measure while this runs.
# CARGO_CACHE may name an already fetched Cargo home. Cargo still verifies every crate against the lockfile.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
[[ $# == 1 ]] || { echo 'Usage: build.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
[[ $(rustc --version) == 'rustc 1.97.1 '* ]] || { echo 'Need rustc 1.97.1' >&2; exit 2; }
cargo_home=$(realpath -m "${CARGO_CACHE:-$out/cargo}")
. adapters/blood-env.sh

# The workspace manifest only covers core/, so the adapter is built in a copy next to the unchanged engine.
build_blood() { # directory, binary, optional sed fault
  mkdir -p "$1/core"
  cp workspace.blood "$1/"
  cp -r core/bevm "$1/core/bevm"
  # Lint needs the caller of the host API.
  cp -r core/hosted "$1/core/hosted"
  cp -r adapters/bench/blood "$1/core/bench"
  cd "$1"
  blood_env "$1.blood"
  if [[ -n "${3-}" ]]; then
    echo "fault: $3"
    sed -i "$3" core/bevm/frame.blood
  else
    "$blood" check
    "$blood" lint
    # The VM has no clock, so it runs the engine's tests and native runs all of them.
    "$blood" test core/bevm --engine vm
    "$blood" test --engine native
  fi
  "$blood" build bench.cli.main --release -o "$2"
}
build_revm() {
  unset CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET RUSTC_WRAPPER
  export CARGO_HOME="$cargo_home" CARGO_INCREMENTAL=0 CARGO_TARGET_DIR="$out/target"
  # Blood's release build targets x86-64-v3 and keeps overflow checks.
  export RUSTFLAGS="-C target-cpu=x86-64-v3 -C overflow-checks=on --remap-path-prefix=$root=/bevm --remap-path-prefix=$cargo_home=/cargo"
  echo "RUSTFLAGS=$RUSTFLAGS"
  cargo test --release --locked --manifest-path adapters/bench/revm/Cargo.toml
  cargo build --release --locked --manifest-path adapters/bench/revm/Cargo.toml
  cp "$out/target/release/revm-bench" "$out/revm-bench"
  cargo tree --locked --prefix none -f '{p} [{f}]' --manifest-path adapters/bench/revm/Cargo.toml | sort -u
}
mkdir "$out/good" "$out/bad"
(build_blood "$out/good" "$out/bevm-bench") > "$out/blood.log" 2>&1 & a=$!
(build_blood "$out/bad" "$out/bevm-wrong" 's/f.charge(2)?/f.charge(3)?/') > "$out/wrong.log" 2>&1 & b=$!
(build_revm) > "$out/revm.log" 2>&1 & c=$!
bad=0
wait "$a" || { tail -40 "$out/blood.log"; bad=1; }
wait "$b" || { tail -40 "$out/wrong.log"; bad=1; }
wait "$c" || { tail -40 "$out/revm.log"; bad=1; }
[[ $bad == 0 ]] || exit 1
! cmp -s "$out/good/core/bevm/frame.blood" "$out/bad/core/bevm/frame.blood" || { echo 'The fault changed nothing' >&2; exit 1; }
{
  for log in blood wrong revm; do echo "## $log"; cat "$out/$log.log"; done
  echo '## contract'
  BEVM_BENCH=$out/bevm-bench REVM_BENCH=$out/revm-bench python3 -B -m unittest tests/test_bench.py 2>&1
  (cd "$out" && sha256sum bevm-bench revm-bench bevm-wrong)
} | sed -e "s#$out#/out#g" -e "s#$cargo_home#/cargo#g" -e "s#$root#/bevm#g" -e "s#$HOME#~#g" | grep -v -E '^ *(Downloading|Downloaded) ' | tee "$out/build.log"
