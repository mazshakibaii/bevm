#!/usr/bin/env bash
# Build the program `bevm`: build.sh OUT, where OUT does not exist yet. docs/fork-diff.md says how to use it.
# Needs Linux x86-64, an x86-64-v3 CPU, clang-18 with lld, curl and tar. Downloads the pinned compiler if it isn't there, and links the committed
# archive of bevm_native, whose sources standalone/direct/test.sh proves.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 && -n $1 ]] || { echo 'usage: build.sh OUT' >&2; exit 2; }
[[ ! -e $1 && ! -L $1 ]] || { echo "$1 exists" >&2; exit 1; }
mkdir -p "$(dirname "$1")"
out=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
. "$root/standalone/direct/env.sh"
cd "$root"
blood build bevm_diff.cli.main --release -o "$work/bevm" >&2
[[ -x $work/bevm ]] || { echo 'No executable' >&2; exit 1; }
mv "$work/bevm" "$out"
echo "$out"
