#!/usr/bin/env bash
# Check and build the BEVM side as NEW_DIR/bevm-blocks. Usage: build.sh ABSOLUTE_NEW_DIR
# The workspace, the store and the caches are in NEW_DIR/work. BLOOD may name an installed 0.0.22 binary, and BLOOD_CC the linker
# of tools/release/pin-linker.sh. The native library is the committed archive, which is what users get.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
out=$1 work=$1/work
blood=${BLOOD:-$(bash "$root/tools/blood/install.sh")/blood}
mkdir "$out"
mkdir -p "$work"/{core,standalone,cache,state}
(cd "$root/standalone/bevm_native/native" && sha256sum --check --quiet SHA256SUMS)
cp "$root/workspace.blood" "$work/"
cp -r "$root"/core/{bevm,bevm_block,eth_modexp,eth_tx,eth_trie} "$work/core/"
cp -r "$root/standalone/bevm_native" "$work/standalone/"
mkdir "$work/core/bevm_blocks"
cp "$root"/experiments/blocks/blood/*.blood "$work/core/bevm_blocks/"
cd "$work"
export BLOOD_DB=$work/store BLOOD_OBJ_CACHE=$work/objs XDG_CACHE_HOME=$work/cache XDG_STATE_HOME=$work/state BLOOD_CC=${BLOOD_CC:-clang-18}
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
[[ $("$blood" --version) == 'blood 0.0.22 '* ]] || { echo 'Need Blood 0.0.22' >&2; exit 2; }
"$blood" check
# By name, because this workspace leaves most of the libraries' functions unused.
"$blood" lint core/bevm_blocks/blocks.blood
"$blood" build bevm_blocks.main --release -o "$out/bevm-blocks"
sha256sum "$out/bevm-blocks"
