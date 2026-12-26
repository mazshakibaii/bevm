#!/usr/bin/env bash
# Build the workloads with pinned Geth and compare them with SHA256SUMS. Usage: run.sh ABSOLUTE_NEW_DIR
# The caches are in NEW_DIR/cache, unless ORACLE_CACHE names an absolute directory to keep them. Needs Go and 1.5 GB.
set -euo pipefail
[[ $# == 1 && $1 == /* ]] || { echo 'Usage: run.sh ABSOLUTE_NEW_DIR' >&2; exit 2; }
mkdir "$1"
cache=${ORACLE_CACHE:-$1/cache}
[[ $cache == /* ]] || { echo 'ORACLE_CACHE must be absolute' >&2; exit 2; }
export GOTOOLCHAIN=go1.25.0 GOPATH=$cache/go GOMODCACHE=$cache/go/mod GOCACHE=$cache/gocache GOFLAGS='-mod=readonly -modcacherw -trimpath' \
  GOWORK=off GOMAXPROCS="${GOMAXPROCS:-2}"
cd "$(dirname "${BASH_SOURCE[0]}")"
go vet .
go run . "$1/cases"
sums=$PWD/SHA256SUMS
cd "$1/cases"
sha256sum --check "$sums"
