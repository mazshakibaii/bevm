#!/usr/bin/env bash
# Build REVM for speed as NEW_DIR/revm-fast, from the source of ../../workloads/revm and main.patch. Usage: build.sh ABSOLUTE_NEW_DIR
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
[[ $(rustc --version) == 'rustc 1.97.1 '* && $(cargo --version) == 'cargo 1.97.1 '* ]] || { echo 'Need Rust and Cargo 1.97.1' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir "$1"
mkdir "$1/crate"
cp "$here"/Cargo.{toml,lock} "$1/crate/"
cp -r "$here"/../../workloads/revm/{src,tests} "$1/crate/"
cp "$here/forget.rs" "$1/crate/src/"
# Run from the output directory, so no Cargo configuration in the checkout applies.
cd "$1/crate"
patch --fuzz=0 --no-backup-if-mismatch src/main.rs "$here/main.patch"
# The processor that Blood builds for, and that Reth's images are built for.
env -u CARGO_ENCODED_RUSTFLAGS -u CARGO_BUILD_TARGET -u RUSTC_WRAPPER RUSTFLAGS='-C target-cpu=x86-64-v3' CARGO_INCREMENTAL=0 \
  CARGO_TARGET_DIR="$1/target" cargo build --release --locked
cp "$1/target/release/state-reference" "$1/revm-fast"
sha256sum "$1/revm-fast"
