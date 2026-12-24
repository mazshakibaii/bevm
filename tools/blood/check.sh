#!/usr/bin/env bash
# Check the actual compiler against an isolated, pinned upstream example.
set -euo pipefail
cd "$(dirname "$0")/../.."
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp .agents/skills/blood/examples/hello.blood "$temp/"
cd "$temp"
export BLOOD_DB="$temp/store" BLOOD_CACHE_DIR="$temp/cache"
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1
"$bin/blood" check hello.blood
