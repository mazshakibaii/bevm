#!/usr/bin/env bash
# Build both programs of rule.md in a new directory: build.sh NEW_DIR. Needs what standalone/build.sh and adapters/state/revm need.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo 'usage: build.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd)
bash "$root/standalone/build.sh" "$work/bevm-signed"
cp -r "$root/adapters/state/revm" "$work/revm"
python3 -B "$here/tracer.py" "$work/revm/src/main.rs"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$work/target}
cargo build --release --locked -j "${JOBS:-2}" --manifest-path "$work/revm/Cargo.toml"
cp "$CARGO_TARGET_DIR/release/state-reference" "$work/revm-observe"
(
  . "$root/standalone/direct/env.sh"
  bash "$root/standalone/direct/workspace.sh" "$work/ws"
  cd "$work/ws"
  rm standalone/signed/*_tests.blood
  cp "$here/observe.blood" standalone/signed/signed_cli.blood
  blood build bevm_signed.cli.main --release -o "$work/bevm-observe"
)
