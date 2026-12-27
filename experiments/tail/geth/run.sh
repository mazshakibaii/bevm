#!/usr/bin/env bash
# Build the workloads of ../../blocks and `reads` with pinned Geth in NEW_DIR/cases, and compare them with their SHA256SUMS.
# Usage: run.sh ABSOLUTE_NEW_DIR. ORACLE_CACHE is that of ../../blocks/geth/run.sh. Needs Go and 2.5 GB.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: run.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cache=${ORACLE_CACHE:-$1/cache}
bash "$here/../../blocks/geth/run.sh" "$1"
export GOTOOLCHAIN=go1.25.0 GOPATH=$cache/go GOMODCACHE=$cache/go/mod GOCACHE=$cache/gocache GOFLAGS='-mod=readonly -modcacherw -trimpath' \
  GOWORK=off GOMAXPROCS="${GOMAXPROCS:-2}"
mkdir "$1/src"
cp "$here"/../../blocks/geth/{go.mod,go.sum,main.go,faults.go} "$here/reads.go" "$1/src/"
cd "$1/src"
# Its helpers are wanted here, and only one main can be.
sed -i 's/^func main() {$/func osaka() {/' main.go
go vet .
go run . "$1/cases"
cd "$1/cases"
sha256sum --check "$here/SHA256SUMS"
