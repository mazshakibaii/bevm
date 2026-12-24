#!/usr/bin/env bash
# Builds the BN254 precompile group. usage: build.sh DEST
# DEST gets libbevm_curves.a, curves.libs with the other archives to link, and curves.blood.
# Needs clang-18 with libstdc++, binutils and curl. Set CURVES_SOURCES to a directory with both archives to build offline.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1" && dest=$(cd "$1" && pwd)
cxx=${CXX:-clang++-18}
work=$(mktemp -d) && trap 'rm -rf "$work"' EXIT
mkdir "$work/evmone" "$work/intx"

fetch() { # NAME URL SHA256
    if [[ -n ${CURVES_SOURCES:-} ]]; then cp "$CURVES_SOURCES/$1.tar.gz" "$work/"
    else curl -sSfL --retry 3 -o "$work/$1.tar.gz" "$2"; fi
    echo "$3  $work/$1.tar.gz" | sha256sum -c --quiet
    tar xzf "$work/$1.tar.gz" -C "$work/$1" --strip-components=1
}
# evmone v0.26.0 and the intx v0.16.0 that it pins. Both are Apache-2.0.
fetch evmone https://github.com/ethereum/evmone/archive/ec946179872b3b9827b855e52b0840c4ea4cb165.tar.gz \
    df8d4c26252646ed39ca870d3574e3f168a0096f6122891480ec6b36e32d787f
fetch intx https://github.com/chfast/intx/archive/v0.16.0.tar.gz \
    dd475b165337aee7a872d1909ce023f68d6bd687c3f3c5aa148b671e6b1096de

lib=$work/evmone/lib
flags=(-std=c++20 -O2 -DNDEBUG -fPIC -fvisibility=hidden -ffile-prefix-map="$work"=. -isystem "$lib" -isystem "$work/intx/include")
"$cxx" "${flags[@]}" -c "$lib/evmone_precompiles/bn254.cpp" -o "$work/bn254.o" & a=$!
"$cxx" "${flags[@]}" -c "$lib/evmone_precompiles/pairing/bn254/pairing.cpp" -o "$work/pairing.o" & b=$!
wait "$a" && wait "$b"
"$cxx" "${flags[@]}" -Wall -Wextra -Werror -c "$here/curves.cpp" -o "$work/curves.o"
# One object that exports only our entry, so another copy of evmone in the same program cannot mix with this one.
ld -r --force-group-allocation -o "$work/all.o" "$work"/{curves,bn254,pairing}.o
objcopy --keep-global-symbol=bevm_curves_run "$work/all.o"
rm -f "$dest/libbevm_curves.a"
ar rcsD "$dest/libbevm_curves.a" "$work/all.o"
# Static C++ runtime, so the program needs only glibc.
echo "$("$cxx" -print-file-name=libstdc++.a) $("$cxx" -print-file-name=libgcc_eh.a)" > "$dest/curves.libs"
cp "$here/curves.blood" "$dest/"
