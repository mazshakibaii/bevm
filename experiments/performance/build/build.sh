#!/usr/bin/env bash
# Build release programs, keeping one Blood store for each: build.sh OUT_DIR [PROGRAM...]
# A store stays warm only for the last program built in it. Source the prepared env from this checkout first.
# Measurements and limits: evidence/performance/build.md
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ $# -ge 1 ] || { echo 'usage: build.sh OUT_DIR [PROGRAM...]' >&2; exit 2; }
keep=${BLOOD_DB:?source the prepared env first}.programs
out=$(realpath -m "$1"); shift
[ $# -gt 0 ] || set -- bevm_tx bevm eth_tx eth_trie # largest first
mkdir -p "$keep" "$out"
exec 9> "$keep/lock"
flock -n 9 || { echo "another build is using $keep" >&2; exit 2; }
[ -f "$keep/checkout" ] || pwd -P > "$keep/checkout"
[ "$(cat "$keep/checkout")" = "$(pwd -P)" ] || { echo "$keep belongs to $(cat "$keep/checkout")" >&2; exit 2; }
lanes=1
# Blood shares its job slots between all builds of a user. With only BLOOD_JOBS slots, a second lane starves the first.
if [ "$(nproc)" -ge 8 ]; then lanes=2; export BLOOD_JOBS=4 BLOOD_JOBSERVER_SLOTS=8; fi

one() {
  local d=$keep/$1
  mkdir -p "$d"
  if BLOOD_DB=$d/store BLOOD_OBJ_CACHE=$d/objs blood build "$1.cli.main" --release -o "$d/program" > "$d/log" 2>&1; then
    cp "$d/program" "$out/.$1.new" && mv "$out/.$1.new" "$out/$1"
  else # Blood leaves the previous program in place, which would then be run by mistake
    rm -f "$out/$1"
    echo "FAILED $1, removed $out/$1" >&2
    tail -20 "$d/log" >&2
    return 1
  fi
}
export -f one
export keep out
printf '%s\n' "$@" | xargs -P "$lanes" -I{} bash -c 'set -euo pipefail; one "$1"' _ {}
(cd "$out" && sha256sum -- "$@")
