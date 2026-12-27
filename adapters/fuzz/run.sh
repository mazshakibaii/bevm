#!/usr/bin/env bash
# Compare BEVM with pinned REVM, and with Geth, on generated transactions, from a checkout with the prepared environment.
#   . "$S/env"; bash adapters/fuzz/run.sh BUILD_DIR run NEW_DIR --cases 1000 --seed 1
#   . "$S/env"; bash adapters/fuzz/run.sh BUILD_DIR replay CASE.json...
#   . "$S/env"; GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR night NEW_DIR --seed NEW --seconds 600
# BUILD_DIR keeps the programs. The Blood ones are built again each time. BEVM_TX names another engine instead.
# COVERAGE=1 also reports what the cases reached. GETH=1 also compares with Geth, and needs Go. EELS=DIR also asks the
# specification, see README.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# -ge 3 ]] || { sed -n 2,8p "$0" >&2; exit 2; }
: "${S:?source the prepared env first}"
build=$(realpath -m "$1") action=$2
shift 2
mkdir -p "$build"
[[ -n ${BEVM_TX:-} ]] || { BEVM_TX=$build/bevm-tx; blood build bevm_tx.cli.main --release -o "$BEVM_TX" >&2; }
blood build eth_tx_cli.cli.main --release -o "$build/tx" >&2
blood build eth_trie_cli.cli.main --release -o "$build/eth-trie" >&2
# The night gives a case that is late more time alone. Its programs must not stop before that.
timeouts=(200 240 300)
[[ $action != night ]] || timeouts=(490 500 120)
quote() { python3 -c 'import shlex, sys; print(shlex.join(sys.argv[1:]))' "$@"; }
bridge=$(quote python3 -B adapters/precompile/bridge.py --timeout ${timeouts[0]} --engine "$(quote "$BEVM_TX" --native)" \
  --backend "$(quote "$S/pc-target/release/native-precompile")")
args=(--bevm "$(quote "$S/txenv/bin/python" -B adapters/state/blood.py --timeout ${timeouts[1]} --decoder "$(quote "$build/tx")" --engine "$bridge")"
  --revm "$(quote "$S/state-target/release/state-reference")" --check-roots "$(quote "$build/eth-trie")"
  --roots "$(quote "$S/stateenv/bin/python" -B adapters/state/roots.py)" --timeout "${timeouts[2]}")
if [[ -n ${COVERAGE:-} && $action == run ]]; then
  if [[ ! -x $build/coverage ]]; then
    rm -rf "$build/source"
    cp -r adapters/state/revm "$build/source"
    patch -s -d "$build/source" -p1 < adapters/fuzz/coverage.patch
    cargo build --release --offline --locked --manifest-path "$build/source/Cargo.toml" --target-dir "$build/cargo" >&2
    cp "$build/cargo/release/state-reference" "$build/coverage"
  fi
  args+=(--coverage "$(quote "$build/coverage")")
fi
if [[ -n ${GETH:-} ]]; then
  # Go checks geth and every library against go.sum. The tests are quick next to the build.
  (cd adapters/fuzz/geth && export GOTOOLCHAIN=go1.25.0 GOWORK=off GOFLAGS='-mod=readonly -modcacherw -trimpath' &&
    go test . && go build -o "$build/geth" .) >&2
  args+=(--geth "$(quote "$build/geth")")
fi
if [[ -n ${EELS:-} ]]; then
  args+=(--judge "$(quote env PYTHONPATH="$EELS/source/src" "$EELS/env/bin/python" -B adapters/fuzz/eels.py)")
fi
exec "$S/txenv/bin/python" -B adapters/fuzz/fuzz.py "$action" "${args[@]}" "$@"
