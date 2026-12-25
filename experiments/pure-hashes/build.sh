#!/usr/bin/env bash
# Build the benchmark of the pure precompiles against the linked ones: build.sh NEW_DIR. Then see measure.py.
# Needs Blood 0.0.22 on PATH and its linker. The linked side uses the prebuilt archive of standalone/bevm_native.
# Do not measure while this runs.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 ]] || { echo 'Usage: build.sh NEW_DIR' >&2; exit 2; }
command -v blood >/dev/null && [[ $(blood --version) == 'blood 0.0.22 '* ]] || { echo 'Put Blood 0.0.22 on PATH' >&2; exit 2; }
mkdir -- "$1"
out=$(cd "$1" && pwd)

# One program holds both backends.
mkdir -p "$out/work/core" "$out/work/standalone"
cp "$root/workspace.blood" "$out/work/"
cp -r "$root"/core/{bevm,bevm_pure,eth_hash,eth_modexp,eth_tx} "$root/experiments/pure-hashes/hash_bench" "$out/work/core/"
cp -r "$root/adapters/bench/blood" "$out/work/core/bench"
cp -r "$root/standalone/bevm_native" "$out/work/standalone/"
cd "$out/work"
rm core/*/*_tests.blood
export BLOOD_DB=$out/store BLOOD_OBJ_CACHE=$out/objs
blood build hash_bench.cli.main --release -o "$out/hash-bench"
git -C "$root" rev-parse HEAD > "$out/COMMIT"
python3 -B "$root/experiments/pure-hashes/measure.py" "$out" --check
