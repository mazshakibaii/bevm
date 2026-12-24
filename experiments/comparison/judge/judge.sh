#!/usr/bin/env bash
# Build the submissions in this checkout and judge each one. Usage: judge.sh [ab ar bb br]
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.." || exit 2
. "$HOME/sprint/env" || exit 2
out=$(mktemp -d) || exit 2
trap 'rm -rf "$out"' EXIT
[ $# -gt 0 ] || set -- ab ar bb br
status=0
for entry in "$@"; do
  echo "== $entry"
  if (cd "$here/../$entry" && ./build.sh "$out/$entry") > "$out/log" 2>&1; then
    python3 -B "$here/check.py" "${entry:0:1}" "$out/$entry" || status=1
  else
    echo "ERROR $entry did not build"; tail -n 20 "$out/log"; status=1
  fi
done
exit $status
