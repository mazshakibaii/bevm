#!/usr/bin/env bash
# Check the workspace with a pinned release and fresh, isolated state.
set -euo pipefail
cd "$(dirname "$0")/../.."
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/cache" "$temp/state"
# XDG_CACHE_HOME does not move native objects in 0.0.22. BLOOD_OBJ_CACHE does.
export BLOOD_DB="$temp/store" XDG_CACHE_HOME="$temp/cache" XDG_STATE_HOME="$temp/state"
export BLOOD_OBJ_CACHE="$temp/cache/objs"
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
"$bin/blood" check
"$bin/blood" test --engine vm
"$bin/blood" lint
