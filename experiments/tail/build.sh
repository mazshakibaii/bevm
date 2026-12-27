#!/usr/bin/env bash
# Build both programs of ../blocks with samples.patch, as NEW_DIR/bevm/bevm-blocks and NEW_DIR/revm/revm-blocks, and NEW_DIR/starter.
# Usage: build.sh ABSOLUTE_NEW_DIR
# BLOOD and BLOOD_CC are those of ../blocks/blood/build.sh. Needs about 2 GB.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$here/../..
mkdir "$1"
mkdir -p "$1/tree/experiments"
cp -r "$root"/{core,standalone,tools,workspace.blood} "$1/tree/"
cp -r "$here/../blocks" "$1/tree/experiments/"
patch --fuzz=0 --no-backup-if-mismatch -p1 -d "$1/tree/experiments/blocks" < "$here/samples.patch"
"${BLOOD_CC:-clang-18}" -O2 -Wall -Werror -o "$1/starter" "$here/starter.c"
bash "$1/tree/experiments/blocks/blood/build.sh" "$1/bevm"
bash "$1/tree/experiments/blocks/revm/build.sh" "$1/revm"
