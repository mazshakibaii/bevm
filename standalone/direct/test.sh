#!/usr/bin/env bash
# Run the engine, signed and native Blood tests, and prove that the sources give the committed archive: test.sh NEW_DIR
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo 'usage: test.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
work=$(cd "$1" && pwd)
. "$root/standalone/direct/env.sh"
bash "$root/standalone/direct/workspace.sh" "$work/ws"
native=standalone/bevm_native/native
(cd "$root/$native" && sha256sum --check --quiet SHA256SUMS)
cmp "$root/$native/libbevm_native.a" "$work/ws/$native/libbevm_native.a" || {
  echo 'The committed archive is not what its sources give with this toolchain:' >&2
  clang-18 --version >&2; ld --version >&2
  exit 1
}
cd "$work/ws"
blood check
# By name, because this workspace leaves most of the engine's library API unused.
blood lint core/bevm/signed_wire.blood standalone/*/*.blood
blood test --engine native --all-reaching > "$work/test.log" 2>&1 || { tail -40 "$work/test.log"; exit 1; }
summary=$(grep -E '^ok listed=0 ' "$work/test.log" | tail -1)
[[ $summary =~ picked=([1-9][0-9]*)\ executed=([0-9]+)\ passed=([0-9]+)\ failed=0\ skipped=0\ refused=0 ]] &&
  [[ ${BASH_REMATCH[1]} == "${BASH_REMATCH[2]}" && ${BASH_REMATCH[1]} == "${BASH_REMATCH[3]}" ]] ||
  { tail -40 "$work/test.log"; exit 1; }
echo "ok ${BASH_REMATCH[1]} passed"
