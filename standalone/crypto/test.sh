#!/usr/bin/env bash
# Build the crypto precompiles in a throwaway workspace and check them. Needs Blood 0.0.22 on PATH, and python3 for the tests only.
# Usage: standalone/crypto/test.sh NEW_DIR
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
mkdir -- "${1:?Usage: test.sh NEW_DIR}"
dir=$(cd "$1" && pwd)

# go-ethereum v1.17.12. Its P-256 set includes Wycheproof's.
geth=https://raw.githubusercontent.com/ethereum/go-ethereum/d3ba1c855165511672968a391c4b51dbfc8db3a0/core/vm/testdata/precompiles
mkdir "$dir/geth"
while read -r sum name; do
  curl -fsSL --retry 3 "$geth/$name.json" -o "$dir/geth/$name.json"
  echo "$sum  $dir/geth/$name.json" | sha256sum --check --quiet
done <<'SUMS'
58c02c28fbe2739e13d77444fa6cd44b1109b3eed6a92926681bcbf032576e7d ecRecover
b66970a383617ebbd036460547e555967b1ce953e3d2a2f5969d5fdff1719983 modexp_eip7883
1a53af443a6312e1d5ffb4f6185de8a80ba090aca00f154b6cabea74ee1c1f69 blake2F
a0c8bd027888d6e3a098c1c4b98483ae26e5480e93011337add3ad2370abcb70 fail-blake2f
72be71957c3e4292d874b3e2a6a2fc2142524433b01cb9a9552b9bb2528c214d p256Verify
SUMS

mkdir -p "$dir/work/bevm/lib"
"$here/build.sh" "$dir/dest"
cp "$root"/core/bevm/*.blood "$dir/dest"/*.blood "$here/tests/vectors.blood" "$dir/work/bevm/"
rm "$dir/work/bevm"/*_tests.blood
cp "$dir/dest/libbevm_crypto.a" "$dir/work/bevm/lib/"
cat >"$dir/work/bevm/package.blood" <<'PACKAGE'
Package {
    name: "bevm"
    entry: "bevm.crypto_vectors.main"
    caps: [.Env, .Stdio]
    ffi: Ffi { symbols: ["bevm_*"], linux: Link { lib_dirs: ["lib"], libs: ["bevm_crypto"] } }
}
PACKAGE
echo 'Workspace { members: ["bevm"], toolchain: "0.0.22" }' >"$dir/work/workspace.blood"
cd "$dir/work"
export BLOOD_DB=$dir/store BLOOD_OBJ_CACHE=$dir/objs
blood build bevm.crypto_vectors.main --release -o "$dir/vectors"
python3 -B -I "$here/tests/check.py" "$dir/vectors" "$dir/geth"
