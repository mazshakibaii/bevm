#!/usr/bin/env bash
# Build the REVM side as NEW_DIR/revm-blocks. Usage: build.sh ABSOLUTE_NEW_DIR
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
[[ $(rustc --version) == 'rustc 1.97.1 '* && $(cargo --version) == 'cargo 1.97.1 '* ]] || { echo 'Need Rust and Cargo 1.97.1' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir "$1"
mkdir "$1/crate"
cp -r "$here"/{Cargo.toml,Cargo.lock,src} "$1/crate/"
# Run from the output directory, so no Cargo configuration in the checkout applies.
cd "$1/crate"
# The processor that Blood builds for, and that Reth's releases for x86-64 Linux are built for.
env -u CARGO_ENCODED_RUSTFLAGS -u CARGO_BUILD_TARGET -u RUSTC_WRAPPER RUSTFLAGS='-C target-cpu=x86-64-v3' CARGO_INCREMENTAL=0 \
  CARGO_TARGET_DIR="$1/target" cargo build --release --locked
cp "$1/target/release/revm-blocks" "$1/revm-blocks"
sha256sum "$1/revm-blocks"
