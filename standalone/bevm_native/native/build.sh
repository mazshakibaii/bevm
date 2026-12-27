#!/usr/bin/env bash
# Build libbevm_native.a from pinned sources: build.sh OUT_DIR. It writes only that file, which needs only glibc.
# Needs Linux x86-64, clang-18, the C headers of glibc, binutils, curl, dpkg-deb and tar. Installs nothing.
# BEVM_NATIVE_SOURCES names a directory that keeps the verified downloads, so that a second build needs no network.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
[[ $# == 1 && -n $1 ]] || { echo 'usage: build.sh OUT_DIR' >&2; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sources=${BEVM_NATIVE_SOURCES:-$work/sources}
mkdir -p "$sources"
sources=$(cd "$sources" && pwd)

fetch() { # SHA256 URL FILE
  local file=$sources/$3
  if ! echo "$1  $file" | sha256sum --check --status 2> /dev/null; then # Missing, or kept from another version of this list.
    curl -fsSL --retry 3 "$2" -o "$file.part"
    mv "$file.part" "$file"
  fi
  echo "$1  $file" | sha256sum --check --quiet || { echo "$3 is not the pinned file" >&2; exit 1; }
}
# Ubuntu 24.04 packages. The digests are from the signed noble indexes.
ubuntu=https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/pool
gcc=13.3.0-6ubuntu2~24.04.2_amd64.deb
fetch a45c99ce55d665a421ad64762bd9d764c6036e0c88fe8355108522497989e74e "$ubuntu/main/o/openssl/libssl-dev_3.0.13-0ubuntu3.18_amd64.deb" libssl.deb
fetch 5e1ad07b7381a525c63f02bf0132ca4d57d496f1500812dbf0ef2d16ba584f59 "$ubuntu/main/g/gcc-13/libstdc++-13-dev_$gcc" libstdc++.deb
fetch 577669ab6c521d0b874575d0a680b716cbc8bbdcd03840551c61fe249a4b7b4c "$ubuntu/main/g/gcc-13/libgcc-13-dev_$gcc" libgcc.deb
# libsecp256k1 v0.4.1. Its Git tree is the one of the tag that a maintainer signed.
fetch ba34be4319f505c5766aa80b99cfa696cbb2993bfecf7d7eb8696106c493cb8c https://github.com/bitcoin-core/secp256k1/archive/1ad5185cd42c0636104129fcc9f6a4bf9c67cc40.tar.gz secp256k1.tar.gz
# evmone v0.26.0 and the intx v0.16.0 that it pins.
fetch df8d4c26252646ed39ca870d3574e3f168a0096f6122891480ec6b36e32d787f https://github.com/ethereum/evmone/archive/ec946179872b3b9827b855e52b0840c4ea4cb165.tar.gz evmone.tar.gz
fetch dd475b165337aee7a872d1909ce023f68d6bd687c3f3c5aa148b671e6b1096de https://github.com/chfast/intx/archive/v0.16.0.tar.gz intx.tar.gz
# The versions and digests of adapters/precompile/Cargo.lock.
fetch c20659f9bbee16cbbd2f7393e40ab6309f5a98f76a2eb57a995ec508b72387fe https://static.crates.io/crates/blst/blst-0.3.17.crate blst.tar.gz
fetch 38d04308254695569fdb9bfe3bacc1c91837a670d0806605eb82d63748fbd3a6 https://static.crates.io/crates/c-kzg/c-kzg-2.1.8.crate c-kzg.tar.gz

for deb in libssl libstdc++ libgcc; do dpkg-deb --extract "$sources/$deb.deb" "$work/root"; done
for name in secp256k1 evmone intx blst c-kzg; do
  mkdir "$work/$name"
  tar -xzf "$sources/$name.tar.gz" -C "$work/$name" --strip-components=1
done
include=$work/root/usr/include lib=$work/root/usr/lib/x86_64-linux-gnu gcclib=$work/root/usr/lib/gcc/x86_64-linux-gnu/13
secp=$work/secp256k1 evmone=$work/evmone/lib blst=$work/blst/blst kzg=$work/c-kzg/src

# The C++ headers of the pinned package, because Clang would take those of the newest GCC on the host.
cxx=(clang++-18 -nostdinc++ -isystem "$include/c++/13" -isystem "$include/x86_64-linux-gnu/c++/13" -std=c++20 -O2 -fPIC -fno-addrsig -ffile-prefix-map="$work"=. -ffile-prefix-map="$here"=.)
crypto=("${cxx[@]}" -fno-exceptions -fno-rtti -Wall -Wextra -Werror)
curves=("${cxx[@]}" -DNDEBUG -isystem "$evmone" -isystem "$work/intx/include")
cc=(clang-18 -O2 -fPIC -fno-addrsig -fno-builtin -DNDEBUG -D__BLST_PORTABLE__ -ffile-prefix-map="$work"=. -ffile-prefix-map="$here"=. -I"$blst/bindings" -I"$kzg")
mkdir "$work/objects"
cd "$work/objects"
"${curves[@]}" -c "$evmone/evmone_precompiles/bn254.cpp" & pids=($!)
"${curves[@]}" -c "$evmone/evmone_precompiles/pairing/bn254/pairing.cpp" -o bn254_pairing.o & pids+=($!)
"${curves[@]}" -Wall -Wextra -Werror -c "$here/curves.cpp"
"${crypto[@]}" -DOPENSSL_SUPPRESS_DEPRECATED -I"$evmone/evmone_precompiles" -isystem "$include" -isystem "$include/x86_64-linux-gnu" -isystem "$secp/include" -c "$here/crypto.cpp"
"${crypto[@]}" -c "$evmone/evmone_precompiles/blake2b.cpp"
# Only this library is built for x86-64-v3, as Blood builds programs by default. The others run on any x86-64 processor.
for name in secp256k1 precomputed_ecmult precomputed_ecmult_gen; do "${cc[@]}" -DENABLE_MODULE_RECOVERY=1 -march=x86-64-v3 -c "$secp/src/$name.c"; done
"${cc[@]}" -c "$blst/src/server.c"
"${cc[@]}" -c "$blst/build/assembly.S"
"${cc[@]}" -std=c11 -c "$kzg/ckzg.c"
"${cc[@]}" -std=gnu11 -Wall -Wextra -Werror -c "$here/pairing.c"
cat > setup.S <<S
.section .rodata
.global bevm_pairing_setup, bevm_pairing_setup_end
bevm_pairing_setup:
.incbin "$kzg/trusted_setup.txt"
bevm_pairing_setup_end:
.section .note.GNU-stack,"",%progbits
S
clang-18 -c setup.S
for pid in "${pids[@]}"; do wait "$pid"; done

# One object with only the code that our functions reach. Only they stay visible, so its OpenSSL, blst and C++ runtime
# cannot meet another copy in the same program.
keep=(bevm_crypto_{sha256,ripemd160,modexp,blake2f,p256} bevm_recover bevm_curves_run bevm_pairing_{run,sha256})
ld -r -d --gc-sections --force-group-allocation "${keep[@]/#/--undefined=}" -Map="$work/link.map" -o "$work/all.o" \
  {crypto,secp256k1,precomputed_ecmult,precomputed_ecmult_gen,blake2b,curves,bn254,bn254_pairing,pairing,ckzg,server,assembly,setup}.o \
  --start-group "$lib/libcrypto.a" "$gcclib/libstdc++.a" "$gcclib/libgcc_eh.a" --end-group
# GCC's demangler has licence terms of its own, which NOTICES.txt does not cover. curves.cpp keeps it out.
if grep -qF 'cp-demangle' "$work/link.map"; then echo 'The link took cp-demangle.o from libstdc++' >&2; exit 1; fi
objcopy --strip-unneeded --remove-section=.comment "${keep[@]/#/--keep-global-symbol=}" "$work/all.o" "$work/bevm_native.o"
# objcopy leaves GNU-unique symbols visible until they are weak. This one is the empty string of libstdc++'s old ABI.
unique=_ZNSs4_Rep20_S_empty_rep_storageE
objcopy --weaken-symbol="$unique" "$work/bevm_native.o"
objcopy --localize-symbol="$unique" "$work/bevm_native.o"
# Anything else visible could meet another copy in the consumer's program.
seen=$(nm -g --defined-only "$work/bevm_native.o" | awk '{print $3}' | sort)
[[ $seen == "$(printf '%s\n' "${keep[@]}" | sort)" ]] || { echo "The archive shows other names: $seen" >&2; exit 1; }
rm -f "$out/libbevm_native.a"
ar rcsD "$out/libbevm_native.a" "$work/bevm_native.o"
