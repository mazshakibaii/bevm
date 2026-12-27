#!/usr/bin/env bash
# Write the workloads to NEW_DIR/cases, run them on pinned Geth and compare what it finds with geth.json. Usage: geth.sh ABSOLUTE_NEW_DIR
# The caches are in NEW_DIR/cache, unless ORACLE_CACHE names an absolute directory to keep them. Needs Go and 1.5 GB.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: geth.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir "$1"
cache=${ORACLE_CACHE:-$1/cache}
[[ $cache == /* ]] || { echo 'ORACLE_CACHE must be absolute' >&2; exit 2; }
export GOTOOLCHAIN=go1.25.0 GOPATH=$cache/go GOMODCACHE=$cache/go/mod GOCACHE=$cache/gocache GOFLAGS='-mod=readonly -modcacherw -trimpath' \
  GOWORK=off GOMAXPROCS="${GOMAXPROCS:-2}"
cd "$here/../workloads/oracle"
go build -o "$1/oracle" .
python3 -B "$here/generate.py" "$1/cases"
python3 -B "$here/geth.py" "$1/oracle" "$1/cases" > "$1/geth.json"
cmp "$1/geth.json" "$here/geth.json"
echo 'geth.sh: Geth finds what geth.json pins'
