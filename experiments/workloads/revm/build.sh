#!/usr/bin/env bash
# Build the REVM side of the workload benchmark. Usage: build.sh ABSOLUTE_NEW_OUTDIR
# Produces OUTDIR/revm-bench. The manifest and lockfile of adapters/state/revm supply the pin and the release profile.
set -euo pipefail
die() { echo "build: $*" >&2; exit 2; }
[[ $# == 1 && $1 == /* ]] || die 'Usage: build.sh ABSOLUTE_NEW_OUTDIR'
[[ ! -e $1 ]] || die "$1 already exists"
[[ $(rustc --version) == 'rustc 1.97.1 '* && $(cargo --version) == 'cargo 1.97.1 '* ]] || die 'Need Rust and Cargo 1.97.1'
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
pins=$here/../../../adapters/state/revm
mkdir -p "$1/crate"
out=$(realpath "$1")
cp "$pins/Cargo.toml" "$pins/Cargo.lock" "$out/crate/"
cp -r "$here/src" "$here/tests" "$out/crate/"
# Run from the output directory, so no Cargo configuration in the checkout applies.
cd "$out/crate"
env -u RUSTFLAGS -u CARGO_ENCODED_RUSTFLAGS -u CARGO_BUILD_TARGET -u RUSTC_WRAPPER CARGO_INCREMENTAL=0 \
  CARGO_TARGET_DIR="$out/target" cargo build --release --locked
cp "$out/target/release/state-reference" "$out/revm-bench"
sha256sum "$out/revm-bench"
