#!/usr/bin/env bash
# Build the tiny program natively in two fresh directories and compare the bytes.
# Usage: rebuild.sh [NEW_DIR]. Needs Clang 16+ and libLLVM 20.1. Blood loads the host's
# libLLVM for code generation, so another version changes the bytes. Override with BLOOD_LIBLLVM.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=${1:-$(mktemp -d)}
mkdir -p "$out"
out=$(realpath "$out")
[[ -z "$(ls -A "$out")" ]] || { echo "Use a new or empty directory: $out" >&2; exit 2; }
llvm=${BLOOD_LIBLLVM:-$(ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF}')}
[[ -f "$llvm" ]] || { echo 'Need libLLVM 20.1. Run: sudo apt-get install libllvm20' >&2; exit 2; }
bin=$(bash tools/blood/install.sh)
export BLOOD_LIBLLVM="$llvm" BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
for name in one two; do
  cp -r tools/repro/tiny "$out/$name"
  mkdir "$out/$name-cache" "$out/$name-state"
  (
    cd "$out/$name"
    # XDG_CACHE_HOME does not move native objects in 0.0.21. BLOOD_OBJ_CACHE does.
    export BLOOD_DB="$out/$name-store" BLOOD_OBJ_CACHE="$out/$name-cache/objs"
    export XDG_CACHE_HOME="$out/$name-cache" XDG_STATE_HOME="$out/$name-state"
    "$bin/blood" check
    "$bin/blood" test --engine vm
    "$bin/blood" test --engine native
    "$bin/blood" lint
    "$bin/blood" build tiny.main --release -o "$out/$name.bin"
  )
  got=$("$out/$name.bin")
  [[ "$got" == 100000 ]] || { echo "Expected 100000, got $got" >&2; exit 1; }
done
(cd "$out" && sha256sum one.bin two.bin)
cmp "$out/one.bin" "$out/two.bin"
echo "Two clean native builds are byte-identical in $out"
