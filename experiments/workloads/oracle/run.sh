#!/usr/bin/env bash
# Replay the #51 fixtures on pinned geth. Usage: run.sh ABSOLUTE_NEW_OUTDIR [ENGINE...]
# Writes OUTDIR/run/CASE.geth and compares each ENGINE (a workload binary) with it. Optional, and never part of a timed run.
set -euo pipefail
die() { echo "oracle: $*" >&2; exit 2; }
[[ $# -ge 1 && $1 == /* ]] || die 'Usage: run.sh ABSOLUTE_NEW_OUTDIR [ENGINE...]'
[[ ! -e $1 ]] || die "$1 already exists"
for x in go uv python3; do command -v "$x" >/dev/null || die "Missing $x"; done
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$here/../../..
engines=()
for e in "${@:2}"; do [[ -x $e ]] || die "$e is not executable"; engines+=("$(realpath "$e")"); done
mkdir -p "$1/run"
out=$(realpath "$1")
# Go checks geth and every dependency against go.sum as it downloads them. Caches stay in OUTDIR unless ORACLE_CACHE,
# an absolute directory used only for this, names a place to keep them. A rerun then skips compiling geth.
cache=${ORACLE_CACHE:-$out/cache}
[[ $cache == /* ]] || die 'ORACLE_CACHE must be absolute'
export GOTOOLCHAIN=go1.25.0 GOPATH=$cache/go GOMODCACHE=$cache/go/mod GOCACHE=$cache/gocache GOFLAGS='-mod=readonly -modcacherw -trimpath' \
  GOWORK=off GOMAXPROCS="${GOMAXPROCS:-2}"
cd "$here"

python=$out/venv/bin/python
python_lane() {
  grep -E '^(trie|rlp|eth-hash|eth-utils|eth-typing|pycryptodome|hexbytes|sortedcontainers|typing-extensions|toolz|cytoolz|lru-dict|pydantic|pydantic-core|annotated-types|typing-inspection)==' \
    "$root/experiments/dvp/requirements.txt" > "$out/requirements.txt"
  uv venv --quiet -p 3.12 "$out/venv"
  uv pip install --quiet --no-deps -p "$python" -r "$out/requirements.txt"
  "$python" -B test_agree.py
  python3 -B "$here/../fixtures/generate.py" "$out/run"
}
python_lane > "$out/python.log" 2>&1 & lane=$!
go_failed=0
go vet . && go test -count=1 . && go build -o "$out/oracle" . || go_failed=1
wait "$lane" || { cat "$out/python.log" >&2; die 'the Python checks failed'; }
cat "$out/python.log"
[[ $go_failed == 0 ]] || die 'the Go checks failed'

one() {
  local case=$out/run/$1 n=0 e verdict
  "$out/oracle" < "$case.jsonl" > "$case.geth"
  for e in "${engines[@]}"; do
    n=$((n + 1))
    "$e" 1 < "$case.jsonl" > "$case.engine$n"
    # A plain assignment keeps the checker's exit status, which `echo "$(...)"` would lose.
    verdict=$("$python" -B "$here/agree.py" "$case.jsonl" "$case.geth" "$case.engine$n")
    echo "engine$n $verdict" > "$case.result$n"
  done
}
pids=()
for c in eth transfer swap block; do one "$c" & pids+=($!); done
failed=0
for p in "${pids[@]}"; do wait "$p" || failed=1; done
for c in eth transfer swap block; do
  [[ ! -s $out/run/$c.geth ]] || echo "geth $c $(tail -n1 "$out/run/$c.geth" | sed -E 's/,"logsBloom":"[^"]*"//')"
  cat "$out/run/$c".result* 2>/dev/null || true
done
(cd "$out" && sha256sum run/*.jsonl run/*.geth)
[[ $failed == 0 ]] || die 'a case failed or an engine disagrees with geth'
echo 'oracle: all cases pass'
