#!/usr/bin/env bash
# Check BLS12-381 and KZG of bevm_native against go-ethereum's vectors and the EIP rules: test.sh NEW_DIR
# Needs what build.sh needs, and Python. Downloads the pinned vectors. BEVM_VECTORS names a directory that keeps them.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo "usage: test.sh NEW_DIR" >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd)
. "$root/standalone/direct/probe.sh"
python3 -B "$here/tests/check.py" "$work/probe"
