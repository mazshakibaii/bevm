#!/usr/bin/env bash
# Build the submissions in this checkout and judge each one. Usage: judge.sh [ab ar bb br]
# Needs Blood 0.0.21 and Rust 1.97.1 in the caller's environment, for example from tools/evm/prepare.sh.
# CHECK=/path/to/check.py selects another evaluator.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
check=${CHECK:-$here/check.py}
out=$(mktemp -d) || exit 2
trap 'rm -rf "$out"' EXIT
[ $# -gt 0 ] || set -- ab ar bb br
status=0
for entry in "$@"; do
  echo "== $entry"
  if (cd "$here/../$entry" && ./build.sh "$out/$entry") > "$out/log" 2>&1; then
    python3 -B "$check" "${entry:0:1}" "$out/$entry" || status=1
  else
    echo "ERROR $entry did not build"; tail -n 20 "$out/log"; status=1
  fi
done
exit $status
