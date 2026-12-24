#!/usr/bin/env bash
# Compare REVM rlibs at one path, at two paths, and at two paths with remapping,
# then run the upstream interpreter tests. Usage: paths.sh NEW_DIR
# Differences are observations, not failures. Only the same-path pair must match.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ $# == 1 ]] || { echo 'Usage: paths.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"
root=$(realpath "$1")
[[ -z "$(ls -A "$root")" ]] || { echo "Use a new or empty directory: $root" >&2; exit 2; }
compare() { # label, two digest files
  local same
  same=$(comm -12 <(sort "$2") <(sort "$3") | wc -l)
  echo "## $1"
  grep -h ' librevm_interpreter-' "$2" "$3"
  echo "$same of $(wc -l < "$2") rlibs identical"
}
remap() { (
  cd "$root/$1/revm"
  export CARGO_HOME="$root/$1/cargo" CARGO_INCREMENTAL=0 CARGO_TARGET_DIR="$root/$1/revm/target-remap"
  export RUSTFLAGS="--remap-path-prefix=$root/$1/revm=/revm --remap-path-prefix=$root/$1/cargo=/cargo"
  cargo build --release --locked --offline -j4 -p revm-interpreter
  cd target-remap/release/deps
  sha256sum -- *.rlib > "$root/$1/remap.sha256"
) > "$root/remap-$1.log" 2>&1; }

twice() {
  for n in 1 2; do
    bash tools/repro/revm.sh "$root/canon" > "$root/canon-$n.log" 2>&1
    mv "$root/canon" "$root/canon-$n"
  done
}
twice & c=$!
bash tools/repro/revm.sh "$root/a" > "$root/a.log" 2>&1 & a=$!
bash tools/repro/revm.sh "$root/b" > "$root/b.log" 2>&1 & b=$!
wait "$a"; wait "$b"; wait "$c"
compare 'Same path, two fresh builds. revm.sh ROOT/canon, moved aside and repeated' \
  "$root/canon-1/rlibs.sha256" "$root/canon-2/rlibs.sha256"
compare 'Two paths, no remapping. revm.sh ROOT/a and revm.sh ROOT/b' "$root/a/rlibs.sha256" "$root/b/rlibs.sha256"
echo "## Remapped command, in ROOT/X/revm for X = a and b"
echo '$ CARGO_HOME=ROOT/X/cargo CARGO_INCREMENTAL=0 CARGO_TARGET_DIR=ROOT/X/revm/target-remap RUSTFLAGS="--remap-path-prefix=ROOT/X/revm=/revm --remap-path-prefix=ROOT/X/cargo=/cargo" cargo build --release --locked --offline -j4 -p revm-interpreter'
remap a & a=$!
remap b & b=$!
wait "$a"; wait "$b"
compare 'Two paths, remapped' "$root/a/remap.sha256" "$root/b/remap.sha256"

echo '## Upstream tests'
echo '$ CARGO_HOME=ROOT/a/cargo CARGO_INCREMENTAL=0 cargo test --release --locked -p revm-interpreter'
# cargo test also needs rustdoc, which some images leave off PATH.
PATH="$(rustc --print sysroot)/bin:$PATH"
cd "$root/a/revm"
env -u RUSTFLAGS CARGO_HOME="$root/a/cargo" CARGO_INCREMENTAL=0 \
  cargo test --release --locked -p revm-interpreter > "$root/tests.log" 2>&1 || { tail -30 "$root/tests.log"; exit 1; }
grep -E 'Running|Doc-tests|test result' "$root/tests.log" | sed 's/ (.*//'
echo 'exit 0'
cmp "$root/canon-1/rlibs.sha256" "$root/canon-2/rlibs.sha256"
