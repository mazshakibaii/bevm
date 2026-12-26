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
seen=' '
for p; do # Names become paths below, so check them all before touching a file.
  case $p in bevm_tx | bevm | eth_tx | eth_trie) ;; *) echo "unknown program: $p" >&2; exit 2 ;; esac
  case $seen in *" $p "*) echo "repeated program: $p" >&2; exit 2 ;; esac
  seen+="$p "
done
mkdir -p "$keep" "$out"
exec 9> "$keep/lock"
flock -n 9 || { echo "another build is using $keep" >&2; exit 2; }
[ -f "$keep/checkout" ] || pwd -P > "$keep/checkout"
[ "$(cat "$keep/checkout")" = "$(pwd -P)" ] || { echo "$keep belongs to $(cat "$keep/checkout")" >&2; exit 2; }
lanes=1
# Blood shares its job slots between all builds of a user. With only BLOOD_JOBS slots, a second lane starves the first.
if [ "$(nproc)" -ge 8 ]; then lanes=2; export BLOOD_JOBS=4 BLOOD_JOBSERVER_SLOTS=8; fi

one() {
  local package=$1 # The programs keep the names of evidence/performance/build.md.
  case $1 in bevm) package=bevm_frame ;; eth_tx | eth_trie) package=${1}_cli ;; esac
  local d=$keep/$1 tmp=
  mkdir -p "$d"
  if BLOOD_DB=$d/store BLOOD_OBJ_CACHE=$d/objs blood build "$package.cli.main" --release -o "$d/program" > "$d/log" 2>&1 \
    && tmp=$(mktemp "$out/.$1.XXXXXXXX") && cp --preserve=mode "$d/program" "$tmp" && mv -fT "$tmp" "$out/$1"; then
    return
  fi
  # Blood leaves the previous program in place after a failed build, which would then be run by mistake.
  rm -f "$out/$1" ${tmp:+"$tmp"}
  echo "FAILED $1, removed $out/$1" >&2
  tail -20 "$d/log" >&2
  return 1
}
export -f one
export keep out
printf '%s\n' "$@" | xargs -P "$lanes" -I{} bash -c 'set -euo pipefail; one "$1"' _ {}
(cd "$out" && sha256sum -- "$@")
