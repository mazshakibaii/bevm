#!/usr/bin/env bash
# Check the BN254 precompiles of bevm_native against the frozen EELS fixtures: test.sh NEW_DIR
# Source the env from tools/evm/prepare.sh first. Its $S has the fixtures and a Python with keccak. The rules of
# curves_tests.blood run with direct/test.sh.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && $1 == /* && ! -e $1 ]] || { echo 'usage: test.sh NEW_DIR, absolute and absent' >&2; exit 2; }
work=$1
mkdir -p "$work"
# Fixed name and hash from parity/data/release.json, checked by tools/evm/prepare.sh.
tar xzf "$S/fixtures.tar.gz" -C "$work" --wildcards 'fixtures/state_tests/for_osaka/byzantium/eip19[67]*' & unpack=$!
. "$root/standalone/direct/probe.sh"
wait "$unpack"
"$S/stateenv/bin/python" -I -B "$here/tests/vectors.py" "$work/probe" \
    "$work/fixtures/state_tests/for_osaka/byzantium" | tee "$work/eels.log"
echo "ok $(sed -n 's|^EELS cases: \([0-9]*\)/\1 .*|\1|p' "$work/eels.log") passed"
