#!/usr/bin/env bash
# Shows that a VM unit test can pass while the native program reads a hidden clock.
# Usage: vm_probe.sh. Needs Blood on PATH, clang-18 and libLLVM 20.1.
set -euo pipefail
: "${BLOOD_LIBLLVM:?Set it to libLLVM.so.20.1}"
here=$(realpath "$(dirname "$0")")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export BLOOD_TOOLCHAIN=local BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1 BLOOD_CC=clang-18
probe() (
  cp -r "$here/blood" "$work/$1"
  mkdir "$work/$1/cache" "$work/$1/state"
  export BLOOD_DB="$work/$1/store" BLOOD_OBJ_CACHE="$work/$1/cache/objs"
  export XDG_CACHE_HOME="$work/$1/cache" XDG_STATE_HOME="$work/$1/state"
  cd "$work/$1"
  sed "s/ + std.perf.now_ns()/ + $1()/; /@valid/d; s, //@mutant,," "$here/cases/X1.blood.txt" > frame/frame.blood
  cat > frame/frame_tests.blood <<'T'
namespace frame

test "stores the supplied time" {
    provide { host.Host.Memory(5, 1_700_000_000) } {
        execute()
        assert host.Host.load() == 1_700_000_000
    }
}
T
  echo "== $1"
  for command in "blood check" "blood lint" "blood test --engine vm" "blood test --engine native" \
                 "blood build run.main --release -o case.bin" "./case.bin"; do
    echo "\$ $command"
    status=0
    $command 2>&1 | sed "s,$work,\$WORK,g" || status=$?
    echo "# exit $status"
  done
)
probe std.perf.now_ns
probe std.sync.wait_clock_ns
