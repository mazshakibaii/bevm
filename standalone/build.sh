#!/usr/bin/env bash
# Build the standalone Osaka executable: build.sh OUT, where OUT does not exist yet.
# Needs Linux x86-64, clang-18, libllvm20, cc, dpkg-deb, curl, tar and binutils. Downloads pinned sources.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
[[ $# == 1 && -n $1 ]] || { echo 'usage: build.sh OUT' >&2; exit 2; }
[[ ! -e $1 && ! -L $1 ]] || { echo "$1 exists" >&2; exit 1; }
mkdir -p "$(dirname "$1")"
out=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
. "$root/standalone/direct/env.sh"
bash "$root/standalone/direct/workspace.sh" "$work/ws"
cd "$work/ws"
blood build bevm.signed_cli.main --release -o "$work/bevm-signed" >&2
[[ -x $work/bevm-signed ]] || { echo 'No executable' >&2; exit 1; }
mv "$work/bevm-signed" "$out"
echo "$out"
