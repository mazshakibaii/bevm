#!/usr/bin/env bash
# Build the baseline and the current commit with the pinned Blood only. Usage: build.sh NEW_DIR [BASE_COMMIT]
# Each side gets its own copy, store and caches: bench (adapters/bench/blood), frame (bevm_frame.cli) and hosted.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD base=${2:-6c9ff69}
mkdir -p "$1"
out=$(realpath "$1")
[[ -z "$(ls -A "$out")" ]] || { echo "Use an empty directory: $out" >&2; exit 2; }
command -v blood > /dev/null && [[ $(blood --version) == 'blood 0.0.21 '* ]] || { echo 'Put Blood 0.0.21 on PATH' >&2; exit 2; }
side() { # NAME COMMIT
  local d=$out/$1
  mkdir -p "$d/cache" "$d/state"
  git -C "$root" archive "$2" workspace.blood core adapters/bench/blood | tar -x -C "$d"
  mv "$d/adapters/bench/blood" "$d/core/bench"
  cp -r "$root/experiments/performance/hosted" "$d/core/perf"
  cd "$d"
  export BLOOD_DB=$d/store XDG_CACHE_HOME=$d/cache XDG_STATE_HOME=$d/state BLOOD_OBJ_CACHE=$d/cache/objs
  blood build bench.cli.main --release -o "$out/$1-bench"
  # Older commits have this program inside the library.
  local frame=bevm_frame; [[ -d core/$frame ]] || frame=bevm
  blood build "$frame.cli.main" --release -o "$out/$1-frame"
  blood build perf.cli.main --release -o "$out/$1-hosted"
}
(side old "$base") > "$out/old.log" 2>&1 & a=$!
(side new HEAD) > "$out/new.log" 2>&1 & b=$!
wait $a || { tail -20 "$out/old.log"; exit 1; }
wait $b || { tail -20 "$out/new.log"; exit 1; }
(cd "$out" && git -C "$root" rev-parse "$base" HEAD > COMMITS && sha256sum old-* new-* | tee SHA256SUMS)
