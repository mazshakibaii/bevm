#!/usr/bin/env bash
# Build `bevm` and compare it with bevm-signed on cases from the Osaka and Amsterdam corpora: S=<prepared dir> test.sh NEW_DIR
# S comes from tools/evm/prepare.sh. BEVM_SIGNED names a bevm-signed of the same commit. Without it this builds one.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo 'usage: S=<prepared dir> test.sh NEW_DIR' >&2; exit 2; }
S=$(realpath -e "${S:?the directory made by tools/evm/prepare.sh}")
mkdir -p "$1"
work=$(cd "$1" && pwd)
bash "$root/standalone/diff/build.sh" "$work/bevm" >&2
[[ -n ${BEVM_SIGNED:-} ]] || BEVM_SIGNED=$(bash "$root/standalone/build.sh" "$work/bevm-signed")
. "$root/standalone/direct/env.sh"
cd "$root"
blood build eth_tx_cli.cli.main --release -o "$work/tx" >&2
S=$S BEVM_DIFF=$work/bevm BEVM_SIGNED=$BEVM_SIGNED TX_DECODE=$work/tx \
  "$S/txenv/bin/python" -B -m unittest -v standalone.diff.test_diff > "$work/test.log" 2>&1 || { tail -60 "$work/test.log" >&2; exit 1; }
grep '^corpus ' "$work/test.log"
ran=$(sed -nE 's/^Ran ([1-9][0-9]*) tests? in .*/\1/p' "$work/test.log")
[[ -n $ran && $(tail -1 "$work/test.log") == OK ]] || { echo 'A test was skipped' >&2; tail -5 "$work/test.log" >&2; exit 1; }
echo "ok $ran passed"
