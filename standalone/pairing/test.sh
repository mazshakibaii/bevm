#!/usr/bin/env bash
# Build the library and check it against go-ethereum's vectors and the EIP rules: test.sh NEW_DIR
# Needs Blood, Python and what build.sh needs. Reads vectors from BEVM_VECTORS or downloads the pinned ones.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo "usage: test.sh NEW_DIR" >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd)
mkdir -p "$work/core/bevm/native"
"$here/build.sh" "$work/lib"
cp "$root"/core/bevm/*.blood "$work/lib/pairing.blood" "$work/core/bevm/"
cp "$work/lib/libbevm_pairing.a" "$work/core/bevm/native/"
cp "$here/tests/vectors.blood" "$work/core/bevm/pairing_vectors.blood"
cp "$root/workspace.blood" "$work/"
cat > "$work/core/bevm/package.blood" <<X
Package {
    name: "bevm"
    version: "0.0.1"
    entry: "bevm.pairing_vectors.main"
    caps: [.Env, .Stdio]
    ffi: Ffi {
        symbols: ["bevm_pairing_*"]
        linux: Link { libs: ["bevm_pairing"], lib_dirs: ["native"] }
    }
}
X
export BLOOD_DB=$work/store
(cd "$work" && blood load . >&2 && blood build bevm.pairing_vectors.main -o "$work/vectors" >&2)
python3 -B "$here/tests/check.py" "$work/vectors"
