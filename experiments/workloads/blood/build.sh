#!/usr/bin/env bash
# Check, test and build the Blood workload adapter as NEW_DIR/bevm-bench. Usage: build.sh ABSOLUTE_NEW_DIR
# Each build has its own workspace in NEW_DIR/work. The store and the caches are beside it, because Blood refuses them inside a
# checkout. BLOOD may name an installed 0.0.24 binary.
# Without it tools/blood/install.sh downloads the pinned one.
set -euo pipefail
cd "$(dirname "$0")/../../.."
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
out=$1 work=$1/work
blood=${BLOOD:-$(bash tools/blood/install.sh)/blood}
llvm=${BLOOD_LIBLLVM:-$(ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF}')}
[[ -f "$llvm" ]] || { echo 'Need libLLVM 20.1. Run: sudo apt-get install libllvm20' >&2; exit 2; }
mkdir "$out"
mkdir -p "$work/core" "$out/cache" "$out/state"
cp workspace.blood "$work/"
# Lint needs the other callers of the engine.
cp -r core/bevm core/bevm_tx core/hosted "$work/core/"
mkdir "$work/core/workloads"
cp experiments/workloads/blood/*.blood "$work/core/workloads/"
cd "$work"
# The same settings as blood_env in adapters/blood-env.sh.
export BLOOD_DB="$out/store" XDG_CACHE_HOME="$out/cache" XDG_STATE_HOME="$out/state" BLOOD_OBJ_CACHE="$out/cache/objs"
export BLOOD_LIBLLVM="$llvm" BLOOD_CC=${BLOOD_CC:-clang-18}
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON BLOOD_JOBS
[[ $("$blood" --version) == 'blood 0.0.24 '* ]] || { echo 'Need Blood 0.0.24' >&2; exit 2; }
"$blood" --version
"$blood" check
"$blood" lint
"$blood" test core/workloads --engine native
"$blood" build workloads.cli.main --release -o "$out/bevm-bench"
python3 -B "$OLDPWD/experiments/workloads/blood/smoke.py" "$out/bevm-bench"
sha256sum "$out/bevm-bench"
