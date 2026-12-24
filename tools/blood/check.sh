#!/usr/bin/env bash
# Check the workspace with a pinned release and fresh, isolated state.
set -euo pipefail
cd "$(dirname "$0")/../.."
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
# Blood keeps plans and native objects under HOME or XDG_CACHE_HOME.
export BLOOD_DB="$temp/store" HOME="$temp"
unset XDG_CACHE_HOME
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
"$bin/blood" check
"$bin/blood" test --engine vm
"$bin/blood" lint
