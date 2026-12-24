#!/usr/bin/env bash
# Fetch the pinned REVM tag and build revm-interpreter from its lockfile.
# Usage: revm.sh NEW_DIR. Creates NEW_DIR/revm, NEW_DIR/cargo and NEW_DIR/rlibs.sha256.
# Cargo embeds paths, so byte comparison needs two builds at the same NEW_DIR.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 1 ]] || { echo 'Usage: revm.sh NEW_DIR' >&2; exit 2; }
repo=$(jq -r .revm.repo parity/data/baselines.json)
tag=$(jq -r .revm.tag parity/data/baselines.json)
commit=$(jq -r .revm.commit parity/data/baselines.json)
lock=a6122ff590e9969eac327a07b606f2b9f07b41eae61281549e40b9560271a054
rust=1.97.1
actual=$(rustc --version)
[[ "$actual" == "rustc $rust "* ]] || {
  echo "Need rustc $rust, found $actual. Run: rustup toolchain install $rust && export RUSTUP_TOOLCHAIN=$rust" >&2
  exit 2
}
mkdir -p "$1"
root=$(realpath "$1")
[[ -z "$(ls -A "$root")" ]] || { echo "Use a new or empty directory: $root" >&2; exit 2; }
git init -q "$root/revm"
git -C "$root/revm" fetch -q --depth 1 "https://github.com/$repo" "refs/tags/$tag:refs/tags/$tag"
git -C "$root/revm" -c advice.detachedHead=false checkout -q "$tag"
[[ $(git -C "$root/revm" rev-parse HEAD) == "$commit" ]] || { echo "Tag $tag moved" >&2; exit 1; }
echo "$lock  $root/revm/Cargo.lock" | sha256sum --check --quiet
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS CARGO_TARGET_DIR CARGO_BUILD_TARGET RUSTC_WRAPPER
export CARGO_HOME="$root/cargo" CARGO_INCREMENTAL=0
cd "$root/revm"
cargo build --release --locked -p revm-interpreter
echo "$lock  Cargo.lock" | sha256sum --check --quiet
(cd target/release/deps && sha256sum -- *.rlib) > "$root/rlibs.sha256"
sha256sum "$root/rlibs.sha256"
