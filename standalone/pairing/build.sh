#!/usr/bin/env bash
# Build the BLS12-381 and KZG library for the standalone executable: build.sh DEST
# Needs clang-18, binutils, sha256sum and tar. Downloads two pinned crates, or reads them from BEVM_CRATES.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
[[ $# == 1 ]] || { echo "usage: build.sh DEST" >&2; exit 2; }
mkdir -p "$1"
dest=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The versions and digests of adapters/precompile/Cargo.lock.
fetch() {
  local name=$1-$2 digest=$3 file=$work/$1.crate
  if [[ -n ${BEVM_CRATES:-} && -f $BEVM_CRATES/$name.crate ]]; then
    cp "$BEVM_CRATES/$name.crate" "$file"
  else
    curl --fail --silent --show-error --location --retry 3 "https://static.crates.io/crates/$1/$name.crate" -o "$file"
  fi
  echo "$digest  $file" | sha256sum --check --quiet || { echo "$name is not the pinned release" >&2; exit 1; }
  tar -xzf "$file" -C "$work"
}
fetch blst 0.3.17 c20659f9bbee16cbbd2f7393e40ab6309f5a98f76a2eb57a995ec508b72387fe
fetch c-kzg 2.1.8 38d04308254695569fdb9bfe3bacc1c91837a670d0806605eb82d63748fbd3a6
blst=$work/blst-0.3.17/blst
kzg=$work/c-kzg-2.1.8/src

cc=${CC:-clang-18}
flags=(-O2 -fPIC -fno-builtin -DNDEBUG -D__BLST_PORTABLE__ -ffile-prefix-map="$work"=. -I"$blst/bindings" -I"$kzg")
"$cc" "${flags[@]}" -c "$blst/src/server.c" -o "$work/server.o"
"$cc" "${flags[@]}" -c "$blst/build/assembly.S" -o "$work/assembly.o"
"$cc" "${flags[@]}" -std=c11 -c "$kzg/ckzg.c" -o "$work/ckzg.o"
"$cc" "${flags[@]}" -std=gnu11 -Wall -Wextra -Werror -c "$here/adapter.c" -o "$work/adapter.o"
cat > "$work/setup.S" <<X
.section .rodata
.global bevm_pairing_setup, bevm_pairing_setup_end
bevm_pairing_setup:
.incbin "$kzg/trusted_setup.txt"
bevm_pairing_setup_end:
.section .note.GNU-stack,"",%progbits
X
"$cc" -c "$work/setup.S" -o "$work/setup.o"

# One object that exports only the adapter, so its blst cannot meet another one.
ld -r "$work"/{adapter,ckzg,server,assembly,setup}.o -o "$work/pairing.o"
objcopy --wildcard --keep-global-symbol='bevm_pairing_run' --keep-global-symbol='bevm_pairing_sha256' "$work/pairing.o"
rm -f "$dest/libbevm_pairing.a"
ar rcsD "$dest/libbevm_pairing.a" "$work/pairing.o"
echo > "$dest/pairing.libs"
cp "$here/pairing.blood" "$dest/"
