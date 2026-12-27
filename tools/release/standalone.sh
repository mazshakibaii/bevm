#!/usr/bin/env bash
# Build the standalone executable from one clean commit, run all its tests and the whole corpus of every fork on exactly that file.
# Then do the same with the block program and every official block test from Paris to Amsterdam, which take 3.6 GB in S.
# Usage: bash tools/release/standalone.sh NEW_DIR --prepared S. S comes from tools/evm/prepare.sh. See docs/standalone.md.
# It adds to verify.sh and replaces none of it. Exit 0 and NEW_DIR/summary.json only if all of it ran and passed.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
. tools/release/clean-env.sh
root=$PWD
die() { echo "NOT VERIFIED: $*" >&2; exit 1; }
[[ $# == 3 && $1 != -* && $2 == --prepared ]] || { echo 'Usage: standalone.sh NEW_DIR --prepared S' >&2; exit 2; }
out=$(realpath -m "$1") S=$(realpath -m "$3")
[[ ! -e $out ]] || die "$out exists. Use a new directory"
[[ $out/ != "$root"/* ]] || die 'Use a directory outside the checkout'
[[ -f $S/env ]] || die "$S is not prepared. Run bash tools/evm/prepare.sh $S first"
clean() { [[ -z $(git status --porcelain --untracked-files=all) ]]; }
clean || die 'The checkout has local changes. Commit them first, so that the summary names what was tested'
commit=$(git rev-parse HEAD)
. "$S/env"
export S
mkdir -p "$out/logs"
began=$SECONDS
part() { # NAME COMMAND... in a subshell with an empty Blood store of its own, so that parts can run side by side.
  local name=$1; shift
  echo "[$((SECONDS - began)) s] $name"
  (
    export BLOOD_DB=$out/build/$name/store BLOOD_OBJ_CACHE=$out/build/$name/objs
    export XDG_CACHE_HOME=$out/build/$name/cache XDG_STATE_HOME=$out/build/$name/state
    mkdir -p "$XDG_CACHE_HOME" "$XDG_STATE_HOME"
    exec "$@"
  ) > "$out/logs/$name.log" 2> "$out/logs/$name.err" || {
    tail -n 40 "$out/logs/$name.log" "$out/logs/$name.err" >&2
    die "$name failed. The logs are in $out/logs"
  }
}

bin=$out/bevm-signed
# S keeps the pinned downloads. Every part checks their digests, whoever put them there.
export BEVM_NATIVE_SOURCES=$S/sources BEVM_VECTORS=$S/vectors
part build bash standalone/build.sh "$bin"
[[ -f $bin && -x $bin ]] || die 'The build made no program'
built=$(sha256sum < "$bin")
export BEVM_SIGNED=$bin # diff/test.sh compares with it.
for name in consumer crypto curves diff direct pairing; do [[ -f standalone/$name/test.sh ]] || die "standalone/$name/test.sh is missing"; done
pids=()
engine=$out/bevm-block
part build-block blood build bevm_block_cli.main --release -o "$engine" & pids+=($!)
# One process for under two minutes, so it costs little beside the library tests. score.py checks the files, whoever made them.
[[ -e $S/blocks ]] || { part freeze-blocks python3 -B adapters/block/freeze.py "$S/fixtures.tar.gz" "$S/blocks" & pids+=($!); }
for script in standalone/*/test.sh; do
  name=$(basename "$(dirname "$script")")
  part "test-$name" bash "$script" "$out/$name" & pids+=($!)
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
((!failed)) || die 'A library test, or the build or freeze for the block tests, failed'
engine_built=$(sha256sum < "$engine")
# The corpora have time limits, so nothing else runs beside them.
part test-signed-transactions bash standalone/tests/run.sh "$bin" "$out/tests"
# The block program recovers signers at their turn with one thread, and all of them first with several. No test runs twice. Prague is the
# one network with one thread, because it has transactions of every type.
blocks() { # REPORT THREADS NETWORK...
  local report=$1 threads=$2; shift 2
  part "$report" python3 -B adapters/block/score.py "$S/blocks" --engine "env BLOOD_THREADS=$threads $(printf %q "$engine")" --jobs "$(nproc)" \
    --out "$out/tests/$report.json" "${@/#/--network=}"
}
others=$(python3 -c 'import json; print(*(n for n in json.load(open("evidence/block-corpus/summary.json"))["networks"] if n != "Prague"))')
blocks blocks-one-thread 1 Prague
# shellcheck disable=SC2086 # One word for each network.
blocks blocks 4 $others
[[ $(sha256sum < "$bin")$(sha256sum < "$engine") == "$built$engine_built" ]] || die 'A program changed while it was tested'
clean && [[ $(git rev-parse HEAD) == "$commit" ]] || die 'The checkout changed during the run'
python3 -I -B tools/release/standalone_check.py "$out" "$S" "$commit" $((SECONDS - began)) > "$out/summary.part"
mv "$out/summary.part" "$out/summary.json"
cat "$out/summary.json"
echo "VERIFIED standalone $commit in $((SECONDS - began)) s"
