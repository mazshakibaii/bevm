#!/bin/sh
# Usage: ./build.sh ABS_OUTPUT_PATH
set -eu
out=$1
cd "$(dirname "$0")"
store=$(mktemp -d)
trap 'rm -rf "$store"' EXIT
export BLOOD_DB="$store/store"
pin=
if taskset -c 0-5 true 2>/dev/null; then pin='taskset -c 0-5'; fi
$pin blood build transient.main --release -o "$out"
