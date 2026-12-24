#!/usr/bin/env bash
# One timed sample of both build flows, then untimed stale-program controls: measure.sh NEW_DIR
# Source the prepared env first. Works on scratch copies of HEAD. Rows go to NEW_DIR/rows.tsv. About 45 s.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) root=$(cd "$(dirname "$0")/../../.." && pwd)
[ $# = 1 ] && [ ! -e "$1" ] || { echo 'usage: measure.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1"; w=$(cd "$1" && pwd)
all='bevm_tx bevm eth_tx eth_trie'
die() { echo "FAIL: $*" >&2; exit 1; }
state() { export BLOOD_DB=$w/$1.state/store BLOOD_OBJ_CACHE=$w/$1.state/cache/objs XDG_CACHE_HOME=$w/$1.state/cache XDG_STATE_HOME=$w/$1.state/state; }
for f in old new; do
  mkdir -p "$w/$f/experiments/performance/build" "$w/$f.bin" "$w/$f.state/cache" "$w/$f.state/state"
  git -C "$root" archive HEAD workspace.blood core | tar -x -C "$w/$f"
  cp "$here/build.sh" "$w/$f/experiments/performance/build/"
done
old() { state old; for p in $all; do (cd "$w/old" && blood build "$p.cli.main" --release -o "$w/old.bin/$p"); done; }
new() { state new; bash "$w/new/experiments/performance/build/build.sh" "$w/new.bin"; }
sums() { (cd "$w/$1.bin" && sha256sum $all | sha256sum | cut -c1-16); }
gas() { echo '{"id":"g","fork":"Osaka","code":"0x5f00","gas":100}' | "$w/$1.bin/bevm" | sed 's/.*"gasLeft":\([0-9]*\).*/\1/'; }
edit() { sed -i "/op == 0x5f {/{n;s/charge($2)/charge($3)/}" "$w/$1/core/bevm/frame.blood"; } # PUSH0
timed() { # FLOW STEP GAS_LEFT
  local a b; a=$(date +%s%N); "$1" > "$w/log" 2>&1 || { cat "$w/log" >&2; die "$1 $2"; }; b=$(date +%s%N)
  [ "$(gas "$1")" = "$3" ] || die "$1 $2: PUSH0 left $(gas "$1") of 100 gas, want $3"
  printf '%s\t%s\t%s\t%d.%03d\t%s\t%s\n' "$(basename "$w")" "$1" "$2" $(((b - a) / 1000000000)) $(((b - a) / 1000000 % 1000)) "$(sums "$1")" "$(cut -d' ' -f1 /proc/loadavg)" | tee -a "$w/rows.tsv"
}
# EIP-3855 charges 2 gas for PUSH0. The edit charges 3.
timed old clean 98; clean=$(sums old)
timed new clean 98; [ "$(sums new)" = "$clean" ] || die 'clean programs differ between flows'
edit old 2 3; timed old edit 97; edited=$(sums old); [ "$edited" != "$clean" ] || die 'the edit changed nothing'
edit new 2 3; timed new edit 97; [ "$(sums new)" = "$edited" ] || die 'edited programs differ between flows'
edit new 3 2; timed new undo 98; [ "$(sums new)" = "$clean" ] || die 'undo did not restore the programs'
timed new nochange 98
(cd "$w/new.bin" && sha256sum $all) > "$w/SHA256SUMS"

# Controls: a compile error must leave no program to run, and another checkout must not use these stores.
cp "$w/new/core/bevm/frame.blood" "$w/frame"
sed -i '/op == 0x5f {/{n;s/charge(2)/charge(true)/}' "$w/new/core/bevm/frame.blood"
if new > "$w/log" 2>&1; then die 'a type error built'; fi
grep -q 'FAILED bevm,' "$w/log" && [ ! -e "$w/new.bin/bevm" ] && [ ! -e "$w/new.bin/bevm_tx" ] || die 'a stale program survived a failed build'
cp "$w/frame" "$w/new/core/bevm/frame.blood"
if (state new; bash "$w/old/experiments/performance/build/build.sh" "$w/other") > "$w/log" 2>&1; then die 'another checkout used these stores'; fi
grep -q 'belongs to' "$w/log" || die 'wrong refusal'
new > "$w/log" 2>&1 && [ "$(sums new)" = "$clean" ] || die 'recovery differs'
echo 'controls ok'
