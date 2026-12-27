#!/usr/bin/env bash
# Build the programs of RULE.md in NEW_DIR/bin and their input in NEW_DIR/cases: build.sh NEW_DIR
# Needs Linux x86-64, clang-18, gcc-13, binutils, curl, dpkg-deb, tar and Python. `archive` links the committed native library. It is
# not timed, but its answers and its instruction count show whether one of the others stands for what BEVM ships.
set -euo pipefail
[[ $# == 1 && -n $1 ]] || { echo 'usage: build.sh NEW_DIR' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir -- "$1"
out=$(cd "$1" && pwd) work=$out/work
mkdir "$work" "$out/bin"
cd "$work"
get() { # SHA256 URL FILE
  curl -fsSL --retry 3 "$2" -o "$3"
  echo "$1  $3" | sha256sum --check --quiet
}
get 597adcb084fb41d073db42080477d6db190a88eea6b366c18593691b867882e5 \
  https://snapshot.ubuntu.com/ubuntu/20261220T000000Z/pool/universe/libs/libsecp256k1/libsecp256k1-dev_0.2.0-2_amd64.deb old.deb
get ba34be4319f505c5766aa80b99cfa696cbb2993bfecf7d7eb8696106c493cb8c \
  https://github.com/bitcoin-core/secp256k1/archive/1ad5185cd42c0636104129fcc9f6a4bf9c67cc40.tar.gz ours.tar.gz # v0.4.1
# The version and digest of experiments/blocks/revm/Cargo.lock. alloy-consensus recovers the signers of a block with it.
get d4387882333d3aa8cb20530a17c69a3752e97837832f34f6dccc760e715001d9 https://static.crates.io/crates/secp256k1-sys/secp256k1-sys-0.10.1.crate crate.tar.gz
mkdir old ours crate
dpkg-deb --extract old.deb old
for name in ours crate; do tar -xzf $name.tar.gz -C $name --strip-components=1; done

# The flags for C in standalone/bevm_native/native/build.sh, without those for blst.
mkdir v3
for file in secp256k1 precomputed_ecmult precomputed_ecmult_gen; do
  flags=(-O2 -fPIC -fno-addrsig -fno-builtin -DNDEBUG -DENABLE_MODULE_RECOVERY=1)
  clang-18 "${flags[@]}" -c ours/src/$file.c -o ours/$file.o
  clang-18 "${flags[@]}" -march=x86-64-v3 -c ours/src/$file.c -o v3/$file.o
done
# What the build script of the crate runs with cc 1.16.0 and `cargo build --release`, seen with strace. The target processor of
# RUSTFLAGS doesn't reach it. The crate renames every symbol and leaves the two callbacks to Rust, so both are put right here.
lib=crate/depend/secp256k1
for file in contrib/lax_der_parsing src/precomputed_ecmult_gen src/precomputed_ecmult src/secp256k1; do
  gcc-13 -O3 -ffunction-sections -fdata-sections -fPIC -m64 -I $lib/ -I $lib/include -I $lib/src -Wall -Wextra -Wno-unused-function \
    -Wno-unused-parameter -DSECP256K1_API= -DENABLE_MODULE_ECDH=1 -DENABLE_MODULE_SCHNORRSIG=1 -DENABLE_MODULE_EXTRAKEYS=1 \
    -DENABLE_MODULE_ELLSWIFT=1 '-Dprintf(...)=' -DECMULT_GEN_PREC_BITS=4 -DECMULT_WINDOW_SIZE=15 -DUSE_EXTERNAL_DEFAULT_CALLBACKS=1 \
    -DENABLE_MODULE_RECOVERY=1 -c $lib/$file.c -o "crate/$(basename $file).o"
done
prefix=rustsecp256k1_v0_10_0_
nm crate/*.o | grep -o "$prefix[a-z0-9_]*" | sort -u | sed "s/^$prefix\(.*\)/& secp256k1_\1/" > names
for object in crate/*.o; do objcopy --redefine-syms=names "$object"; done
for name in illegal error; do echo "void secp256k1_default_${name}_callback_fn(const char* m, void* d) { (void)m; (void)d; __builtin_trap(); }"; done > callbacks.c
gcc-13 -c callbacks.c -o crate/callbacks.o

link() { clang-18 -O2 -Wall -Wextra -Werror "$here/recover.c" "${@:2}" -o "$out/bin/$1"; }
link old -Iold/usr/include old/usr/lib/x86_64-linux-gnu/libsecp256k1.a
link crate -Iours/include crate/*.o
link ours -Iours/include ours/*.o
link v3 -Iours/include v3/*.o
link archive -DARCHIVE "$here/../../standalone/bevm_native/native/libbevm_native.a"
rm -r "$work"
python3 -I -B "$here/cases.py" "$out/cases"
(cd "$out" && sha256sum bin/* cases/*)
