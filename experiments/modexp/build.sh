#!/usr/bin/env bash
# Build the MODEXP benchmark twice, as NEW_DIR/pure (core/eth_modexp) and NEW_DIR/native (standalone/bevm_native).
# Usage: build.sh NEW_DIR. Needs Blood 0.0.22 on PATH, or source the env from tools/evm/prepare.sh. The native
# side links the prebuilt archive of the package. Do not measure while this runs.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
mkdir -- "${1:?Usage: build.sh NEW_DIR}"
out=$(cd "$1" && pwd)
[[ $(blood --version) == 'blood 0.0.22 '* ]] || { echo 'Put Blood 0.0.22 on PATH' >&2; exit 2; }

side() { # NAME DEPS PACKAGE_FIELDS
  local d=$out/$1-ws
  mkdir -p "$d/core/modexp_bench" "$d/standalone"
  cp "$root/workspace.blood" "$d/"
  cp -r "$root"/core/{bevm,eth_modexp,eth_tx} "$d/core/"
  cp -r "$root/standalone/bevm_native" "$d/standalone/"
  cp "$here/bench.blood" "$here/call_$1.blood" "$d/core/modexp_bench/"
  printf 'Package { name: "modexp_bench", entry: "modexp_bench.main", caps: [.Env, .Stdio], deps: [%s]%s }\n' "$2" "${3-}" >"$d/core/modexp_bench/package.blood"
}
side pure 'Dep { name: "eth_modexp" }'
side native 'Dep { name: "bevm", caps: [.Env, .Stdio] }, Dep { name: "bevm_native", caps: [.Env, .Stdio], allow_ffi: true }' ', ffi: Ffi {}'
for name in pure native; do
  # One store for each side. A shared one builds the first side twice.
  (cd "$out/$name-ws" && export BLOOD_DB=$out/$name-ws/store BLOOD_OBJ_CACHE=$out/$name-ws/objs &&
    blood build modexp_bench.main --release -o "$out/$name")
done
! cmp -s "$out/pure" "$out/native" || { echo 'Both sides are the same program' >&2; exit 1; }
