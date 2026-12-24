#!/usr/bin/env bash
# Build the direct crypto precompiles: libbevm_crypto.a with its libraries inside, crypto.libs and crypto.blood.
# Needs curl, dpkg-deb, clang++-18 and binutils on x86-64 Linux. Installs nothing. No Rust, no Python.
# Usage: standalone/crypto/build.sh DEST. DEST/deps keeps the verified downloads, so a second build needs no network.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir -p "${1:?Usage: build.sh DEST}/deps"
dest=$(cd "$1" && pwd)
deps=$dest/deps

fetch() { # SHA256 URL
  local file=$deps/${2##*/}
  if [[ ! -f $file ]]; then
    curl -fsSL --retry 3 "$2" -o "$file.part"
    mv "$file.part" "$file"
  fi
  echo "$1  $file" | sha256sum --check --quiet
}
# Ubuntu 24.04 packages. The digests are from the signed noble indexes.
ubuntu=https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/pool
fetch a45c99ce55d665a421ad64762bd9d764c6036e0c88fe8355108522497989e74e "$ubuntu/main/o/openssl/libssl-dev_3.0.13-0ubuntu3.18_amd64.deb"
fetch 597adcb084fb41d073db42080477d6db190a88eea6b366c18593691b867882e5 "$ubuntu/universe/libs/libsecp256k1/libsecp256k1-dev_0.2.0-2_amd64.deb"
# evmone v0.26.0
evmone=https://raw.githubusercontent.com/ethereum/evmone/ec946179872b3b9827b855e52b0840c4ea4cb165/lib/evmone_precompiles
fetch ab0d51e0c0d8855ad425521237bc2f28a366ebe2cfb449acd5767aaa457e61d4 "$evmone/blake2b.cpp"
fetch 7ef1f123b3eb3655a8ded5f25c98fd687b4c78e59f90060b24ef4f56d4ca0076 "$evmone/blake2b.hpp"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for deb in "$deps"/*.deb; do dpkg-deb --extract "$deb" "$work/root"; done
lib=$work/root/usr/lib/x86_64-linux-gnu
flags=(-std=c++20 -O2 -fPIC -fno-exceptions -fno-rtti -Wall -Wextra -Werror -DOPENSSL_SUPPRESS_DEPRECATED
  -I"$deps" -isystem "$work/root/usr/include" -isystem "$work/root/usr/include/x86_64-linux-gnu")
cd "$work"
clang++-18 "${flags[@]}" -c "$here/crypto.cpp" -o bevm_crypto.o
clang++-18 "${flags[@]}" -c "$deps/blake2b.cpp" -o bevm_blake2b.o
# One archive, so that a program links one name.
ar -M <<MRI
create libbevm_crypto.a
addmod bevm_crypto.o
addmod bevm_blake2b.o
addlib $lib/libsecp256k1.a
addlib $lib/libcrypto.a
save
end
MRI
ranlib -D libbevm_crypto.a
mv libbevm_crypto.a "$dest/"
: >"$dest/crypto.libs"
cp "$here/crypto.blood" "$dest/"
