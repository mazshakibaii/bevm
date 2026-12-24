#!/usr/bin/env bash
# Run the engine, signed and native Blood tests in the joined standalone package: test.sh NEW_DIR
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo 'usage: test.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd)
. "$root/standalone/direct/env.sh"
bash "$root/standalone/direct/workspace.sh" "$work/ws"
cd "$work/ws"
blood check
# By name, because the joined package leaves most of the engine's library API unused.
lanes=$root/standalone
files=("$lanes"/{direct,signed}/*.blood "$lanes/crypto/crypto.blood" "$lanes/curves/curves.blood" "$lanes/pairing/pairing.blood")
files=("${files[@]##*/}")
blood lint "${files[@]/#/core/bevm/}"
blood test --engine native --all-reaching > "$work/test.log" 2>&1 || { tail -40 "$work/test.log"; exit 1; }
summary=$(grep -E '^ok listed=0 ' "$work/test.log" | tail -1)
[[ $summary =~ picked=([1-9][0-9]*)\ executed=([0-9]+)\ passed=([0-9]+)\ failed=0\ skipped=0\ refused=0 ]] &&
  [[ ${BASH_REMATCH[1]} == "${BASH_REMATCH[2]}" && ${BASH_REMATCH[1]} == "${BASH_REMATCH[3]}" ]] ||
  { tail -40 "$work/test.log"; exit 1; }
echo "ok ${BASH_REMATCH[1]} passed"
