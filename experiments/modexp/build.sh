#!/usr/bin/env bash
# Build the MODEXP benchmark twice, as NEW_DIR/pure (core/eth_modexp) and NEW_DIR/native (standalone/crypto).
# Usage: build.sh NEW_DIR. Needs Blood 0.0.22 on PATH, or source the env from tools/evm/prepare.sh, and what
# standalone/crypto/build.sh needs. Do not measure while this runs.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
mkdir -- "${1:?Usage: build.sh NEW_DIR}"
out=$(cd "$1" && pwd)
[[ $(blood --version) == 'blood 0.0.22 '* ]] || { echo 'Put Blood 0.0.22 on PATH' >&2; exit 2; }

# The native side must be inside package bevm, because Blood links only from inside a package. The pure one follows it.
side() { # NAME MEMBERS PACKAGE_FIELDS
  local d=$out/$1-ws
  mkdir -p "$d/bevm"
  cp "$here/bench.blood" "$here/call_$1.blood" "$d/bevm/"
  printf 'Workspace { members: [%s], toolchain: "0.0.22" }\n' "$2" >"$d/workspace.blood"
  printf 'Package { name: "bevm", entry: "bevm.modexp_bench.main", caps: [.Env, .Stdio], %s }\n' "$3" >"$d/bevm/package.blood"
}
side pure '"bevm", "eth_modexp"' 'deps: [Dep { name: "eth_modexp" }]'
cp -r "$root/core/eth_modexp" "$out/pure-ws/"
side native '"bevm"' 'ffi: Ffi { symbols: ["bevm_*"], linux: Link { lib_dirs: ["lib"], libs: ["bevm_crypto"] } }'
"$root/standalone/crypto/build.sh" "$out/crypto"
for file in "$root"/core/bevm/*.blood; do [[ $file == *_tests.blood || $file == */package.blood ]] || cp "$file" "$out/native-ws/bevm/"; done
mkdir "$out/native-ws/bevm/lib"
cp "$out/crypto/crypto.blood" "$out/native-ws/bevm/"
cp "$out/crypto/libbevm_crypto.a" "$out/native-ws/bevm/lib/"
for name in pure native; do
  # One store for each side. A shared one builds the first side twice.
  (cd "$out/$name-ws" && export BLOOD_DB=$out/$name-ws/store BLOOD_OBJ_CACHE=$out/$name-ws/objs &&
    blood build bevm.modexp_bench.main --release -o "$out/$name")
done
! cmp -s "$out/pure" "$out/native" || { echo 'Both sides are the same program' >&2; exit 1; }
