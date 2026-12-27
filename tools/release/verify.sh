#!/usr/bin/env bash
# Build the release binaries from one clean commit, run every required check on exactly those files and write a summary.
# Usage: bash tools/release/verify.sh NEW_DIR [--prepared S] [--expect SHA256SUMS] [--pin-linker] [--offline] [prepare.sh options]
# It prepares the pinned dependencies in S and sets every path itself. Exit 0 and NEW_DIR/summary.json only if all of it
# ran and passed. --expect also requires the four Blood binaries to have the listed digests. See docs/release.md.
# --build-only builds those four as CI does, so with --pin-linker, writes NEW_DIR/engine.sha256 and tests nothing. --reuse COMMIT is for CI: it leaves out the two
# full corpora if the replay of COMMIT passed on the same engine, and the summary then says so and can't be packaged.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
. tools/release/clean-env.sh
root=$PWD
die() { echo "NOT VERIFIED: $*" >&2; exit 1; }
usage='Usage: verify.sh NEW_DIR [--prepared S] [--expect SHA256SUMS] [--pin-linker] [--archive FILE] [--blood DIR] [--offline] [--build-only | --reuse COMMIT]'
[[ $# -ge 1 && $1 != -* ]] || { echo "$usage" >&2; exit 2; }
out=$(realpath -m "$1"); shift
S=/tmp/bevm-env expect='' prepare=() pin_linker=false offline=false build_only=false reuse=''
while (($#)); do
  case $1 in
    --prepared) S=$(realpath -m "${2:?$usage}"); shift 2 ;;
    --expect) expect=$(realpath -e "${2:?$usage}"); shift 2 ;;
    --archive | --blood) prepare+=("$1" "${2:?$usage}"); shift 2 ;;
    --pin-linker) pin_linker=true; shift ;;
    --build-only) build_only=true pin_linker=true; shift ;;
    --reuse) reuse=${2:?$usage}; shift 2 ;;
    --offline) offline=true; prepare+=("$1"); shift ;;
    *) echo "$usage" >&2; exit 2 ;;
  esac
done
if $pin_linker && $offline; then die '--pin-linker requires a download and cannot be used with --offline'; fi
if $build_only && [[ -n $expect$reuse ]]; then die '--build-only tests nothing, so it takes neither --expect nor --reuse'; fi
[[ ! -e $out ]] || die "$out exists. Use a new directory"
[[ $out/ != "$root"/* ]] || die 'Use a directory outside the checkout'
clean() { [[ -z $(git status --porcelain --untracked-files=all) ]]; }
clean || die 'The checkout has local changes. Commit them first, so that the summary names what was tested'
commit=$(git rev-parse HEAD)
began=$SECONDS
say() { echo "[$((SECONDS - began)) s] $*"; }

say "prepare $S"
bash tools/evm/prepare.sh "$S" "${prepare[@]}" || die 'The pinned dependencies are not ready. See the message above'
. "$S/env"
export S
mkdir -p "$out/logs"
if $pin_linker; then
  bash tools/release/pin-linker.sh "$out/linker"
  export BLOOD_CC="$out/linker/bevm-cc"
fi

# The four Blood binaries, with what their bytes depend on. Copy the file to evidence/release-readiness/ to record them.
digests() { grep -E '^[0-9a-f]{64}  (bevm-frame|bevm-tx|eth-trie|eth-tx)$' "$1" | LC_ALL=C sort -k2; }
origin() { sed -n "s/^# $2 //p" "$1"; }
record() {
  {
    echo '# Blood release binaries, built by tools/release/verify.sh. CI builds and tests the same ones. See docs/release.md.'
    echo "# commit $commit"
    echo "# core $(git rev-parse "$commit:core")"
    echo "# libLLVM $(sha256sum < "$BLOOD_LIBLLVM" | cut -d' ' -f1)"
    digests "$out/replay/binaries.sha256"
  } > "$out/engine.sha256"
  [[ $(digests "$out/engine.sha256" | wc -l) == 4 ]] || die 'The replay did not list four Blood binaries'
  (cd "$out/replay/bin" && digests "$out/engine.sha256" | sha256sum --check --quiet) || die 'A binary changed after it was tested'
}
if $build_only; then
  ONLY_BUILD=1 bash evidence/sprint/replay.sh "$out/replay" > "$out/logs/build.log" 2>&1 || { tail -40 "$out/logs/build.log" >&2; die 'The build failed'; }
  record
  clean && [[ $(git rev-parse HEAD) == "$commit" ]] || die 'The checkout changed during the build'
  digests "$out/engine.sha256"
  echo "BUILT, NOT TESTED: $commit in $((SECONDS - began)) s. The digests are in $out/engine.sha256"
  exit
fi

# Each part has its own Blood store and log.
store() {
  export BLOOD_DB=$out/build/$1/store BLOOD_OBJ_CACHE=$out/build/$1/objs XDG_CACHE_HOME=$out/build/$1/cache XDG_STATE_HOME=$out/build/$1/state
  mkdir -p "$XDG_CACHE_HOME" "$XDG_STATE_HOME"
}
# Blood's own count of the tests that ran must equal the tests in the source of the workspace's packages.
blood_tests() { # NAME OPTIONS...
  local name=$1 want members folders; shift
  mapfile -t members < <(sed -n 's/^ *members://p' workspace.blood | grep -o '"[^"]*"' | sed 's/^"/:(glob)/; s|"$|/package.blood|')
  mapfile -t folders < <(git ls-files -- "${members[@]}" | sed 's|/package\.blood$||')
  ((${#members[@]} && ${#folders[@]})) || { echo 'workspace.blood names no package'; return 1; }
  want=$(git grep -hE '^test "' -- "${folders[@]}" | wc -l)
  blood test "$@" | tee "$out/logs/tests-$name"
  [[ $want -gt 0 && $(tail -1 "$out/logs/tests-$name") == "ok listed=0 picked=$want executed=$want passed=$want failed=0 skipped=0 refused=0" ]] ||
    { echo "expected $want passing tests on $name"; return 1; }
}
part_replay() { REUSE=$reuse bash evidence/sprint/replay.sh "$out/replay"; }
part_blood_vm() { store vm; blood check; blood lint; blood_tests vm --engine vm; }
part_blood_native() {
  store native; blood_tests native --engine native; blood_tests release --engine native --release
  blood build hosted.cli.main --release -o "$out/hosted"
}
part_cargo() {
  local at
  for at in precompile:pc-target state/revm:state-target; do
    CARGO_TARGET_DIR=$S/${at#*:} cargo test --release --locked --offline --manifest-path "adapters/${at%:*}/Cargo.toml" | tee "$out/logs/cargo-tests"
    grep -qE '^test result: ok\. [1-9][0-9]* passed; 0 failed; 0 ignored; 0 measured; 0 filtered out' "$out/logs/cargo-tests"
  done
  python3 -I -B tools/release/crates.py --check
}
part_mutants() { # Five planted engine faults that the comparison with REVM must catch.
  BLOOD_DIR=$S/blood bash adapters/mutants.sh "$S/target/release/revm-frame" "$out/mutants"
}
part_kit() {
  (cd parity && sha256sum --check --quiet SHA256SUMS)
  python3 -B -m unittest discover -s parity/tests
  python3 -B parity/tools/settlement_model.py
}
part_python() { # Needs the binaries of the replay and part_blood_native.
  local b=$out/replay/bin name
  export BEVM_FRAME=$b/bevm-frame BEVM_TX=$b/bevm-tx ETH_TRIE=$b/eth-trie TX_DECODE=$b/eth-tx NATIVE_PRECOMPILE=$b/native-precompile
  export BEVM_HOSTED=$out/hosted REVM_FRAME=$S/target/release/revm-frame STATE_REFERENCE=$S/state-target/release/state-reference
  export ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python BEVM_STATE_PYTHON=$S/stateenv/bin/python
  export OSAKA_CASES=$S/osaka BEVM_CORPUS=$S/corpus29
  for name in BEVM_FRAME BEVM_TX ETH_TRIE TX_DECODE NATIVE_PRECOMPILE BEVM_HOSTED REVM_FRAME STATE_REFERENCE ROOT_PYTHON TX_PYTHON BEVM_STATE_PYTHON; do
    [[ -f ${!name} && -x ${!name} ]] || { echo "$name=${!name} is not a program"; return 1; }
  done
  for name in OSAKA_CASES BEVM_CORPUS; do [[ -d ${!name} ]] || { echo "$name=${!name} is not a directory"; return 1; }; done
  # This environment has the pinned trie library, so the trie comparison runs too.
  "$ROOT_PYTHON" -B tools/release/strict.py --jobs 3 --out "$out/tests.json"
}

declare -A pid
start() { # Each part runs in a subshell with errexit, which a plain `if part` would turn off.
  say "start $1"
  (set -e; "part_$1") > "$out/logs/$1.log" 2>&1 &
  pid[$1]=$!
}
stop() { ((!${#pid[@]})) || { pkill -P "$(IFS=,; echo "${pid[*]}")" || :; kill "${pid[@]}" || :; } 2>/dev/null; }
trap stop EXIT
finish() {
  wait "${pid[$1]}" || { tail -40 "$out/logs/$1.log" >&2; die "$1 failed. The whole log is $out/logs/$1.log"; }
  unset "pid[$1]"
  say "$1 passed"
}
start kit; finish kit
# The corpora have time limits, so on a small machine nothing else runs beside it.
if (($(nproc) >= 8)); then
  start replay; start blood_native; start blood_vm
  finish blood_native; start cargo; finish cargo; start mutants; finish mutants; finish blood_vm
  # The replay has built every binary when it starts on the corpus.
  until grep -qs 'full corpus' "$out/replay/steps.log"; do
    kill -0 "${pid[replay]}" 2>/dev/null || finish replay
    sleep 1
  done
  start python; finish python; finish replay
else
  start replay; finish replay
  start blood_native; start blood_vm
  finish blood_native; start cargo; finish cargo; start mutants; finish mutants; finish blood_vm
  start python; finish python
fi

record
if [[ -n $expect ]] && ! diff <(digests "$expect") <(digests "$out/engine.sha256") >&2; then
  # libLLVM comes first, because a new test changes core/ without changing these binaries.
  if [[ $(origin "$expect" libLLVM) != "$(origin "$out/engine.sha256" libLLVM)" ]]; then
    why='libLLVM is not the recorded one. Use the recorded code generator before looking for another cause'
  elif [[ $(origin "$expect" core) != "$(origin "$out/engine.sha256" core)" ]]; then
    why='libLLVM is the recorded one, but core/ is not. If that is intended, record the new binaries with --build-only'
  else
    why='core/ and libLLVM are the recorded ones, so this build is not reproducible. Find out why before a release'
  fi
  die "The Blood binaries differ from $expect. $why. Everything else passed, see $out"
fi
clean && [[ $(git rev-parse HEAD) == "$commit" ]] || die 'The checkout changed during the run'
python3 -I -B tools/release/summary.py "$out" "$commit" "$expect" $((SECONDS - began)) > "$out/summary.part"
mv "$out/summary.part" "$out/summary.json"
sed 's/^NOT RUN/Not run, optional:/;t;d' "$out/logs/python.log"
digests "$out/engine.sha256"
echo "VERIFIED $commit in $((SECONDS - began)) s"
(cd "$out" && sha256sum summary.json)
