#!/usr/bin/env bash
# Build the two programs behind the old figures of 1,171 MB and 671 MB, as NEW_DIR/before and NEW_DIR/after. Usage: old.sh ABSOLUTE_NEW_DIR
# They are the block test programs of the commit that keeps one old copy of an account for undo, and of the one before it. Each is built
# from its own tree with its own compiler, Blood 0.0.22, which BLOOD_OLD may name. Needs the history of the repository.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: old.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
mkdir "$1"
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1 BLOOD_CC=${BLOOD_CC:-clang-18}
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
for build in before:e7f541792f68 after:59df70eb1d66; do
  name=${build%:*} work=$1/$name.work
  mkdir -p "$work"/{tree,cache,state}
  git -C "$root" archive "${build#*:}" | tar -x -C "$work/tree"
  cd "$work/tree"
  export BLOOD_DB=$work/store BLOOD_OBJ_CACHE=$work/cache/objs XDG_CACHE_HOME=$work/cache XDG_STATE_HOME=$work/state
  blood=${BLOOD_OLD:-$(bash tools/blood/install.sh)/blood}
  [[ $("$blood" --version) == 'blood 0.0.22 '* ]] || { echo 'Need Blood 0.0.22' >&2; exit 2; }
  "$blood" build bevm_block_cli.main --release -o "$1/$name"
done
sha256sum "$1/before" "$1/after"
