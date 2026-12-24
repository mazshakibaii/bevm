#!/usr/bin/env bash
# Build the benchmark of the pure precompiles against the linked ones: build.sh NEW_DIR. Then see measure.py.
# Needs Blood 0.0.22 on PATH and the tools of standalone/crypto/build.sh, which downloads its pinned sources.
# Do not measure while this runs.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 ]] || { echo 'Usage: build.sh NEW_DIR' >&2; exit 2; }
command -v blood >/dev/null && [[ $(blood --version) == 'blood 0.0.22 '* ]] || { echo 'Put Blood 0.0.22 on PATH' >&2; exit 2; }
mkdir -- "$1"
out=$(cd "$1" && pwd)
bash "$root/standalone/crypto/build.sh" "$out/native"

# One program holds both backends. Only this copy of the engine's package links a library.
mkdir -p "$out/work/core"
cp "$root/workspace.blood" "$out/work/"
cp -r "$root"/core/{bevm,bevm_pure,eth_hash,eth_modexp} "$root/experiments/pure-hashes/hash_bench" "$out/work/core/"
cp -r "$root/adapters/bench/blood" "$out/work/core/bench"
cd "$out/work"
rm core/*/*_tests.blood
mkdir core/bevm/lib
cp "$out/native/crypto.blood" core/bevm/
cp "$out/native/libbevm_crypto.a" core/bevm/lib/
cat > core/bevm/package.blood <<'PACKAGE'
Package {
    name: "bevm"
    entry: "bevm.cli.main"
    caps: [.Env, .Stdio]
    ffi: Ffi { symbols: ["bevm_*"], linux: Link { lib_dirs: ["lib"], libs: ["bevm_crypto"] } }
}
PACKAGE
export BLOOD_DB=$out/store BLOOD_OBJ_CACHE=$out/objs
blood build hash_bench.cli.main --release -o "$out/hash-bench"
git -C "$root" rev-parse HEAD > "$out/COMMIT"
python3 -B "$root/experiments/pure-hashes/measure.py" "$out" --check
