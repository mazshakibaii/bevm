#!/usr/bin/env bash
# Prepare the pinned EVM replay dependencies once under an absolute directory S. See docs/evm-replay.md.
# Usage: bash tools/evm/prepare.sh S [--archive FIXTURES.tar.gz] [--blood DIR] [--offline] [--older]
# --older also freezes the corpora of the 13 forks before Osaka under S/older. CI does not use it.
# Installs nothing globally. Verifies and keeps finished parts, and refuses to replace anything that differs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
root=$PWD
die() { echo "prepare: $*" >&2; exit 2; }
usage='Usage: prepare.sh ABSOLUTE_DIR [--archive FIXTURES.tar.gz] [--blood DIR] [--offline] [--older]'
[[ ${1:-} == /* ]] || die "$usage"
S=$(realpath -m "$1"); shift
archive='' blood='' offline='' older=''
while (($#)); do
  case $1 in
    --archive) archive=$(realpath -e "${2:?$usage}"); shift 2 ;;
    --blood) blood=$(realpath -e "${2:?$usage}"); shift 2 ;;
    --offline) offline=--offline; shift ;;
    --older) older=older; shift ;;
    *) die "$usage" ;;
  esac
done
[[ $S/ != "$root"/* && $S != / ]] || die 'Use a directory outside the checkout'

# Prerequisites. Nothing here is installed for you.
[[ $(uname -sm) == 'Linux x86_64' ]] || die 'Use Linux x86-64'
for x in git jq curl uv cargo rustc python3 clang-18 ld; do command -v "$x" >/dev/null || die "Missing $x"; done
[[ $(rustc --version) == 'rustc 1.97.1 '* ]] || die 'Need rustc 1.97.1'
[[ $(cargo --version) == 'cargo 1.97.1 '* ]] || die 'Need cargo 1.97.1'
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die 'Need Python 3.11+ as python3'
llvm=${BLOOD_LIBLLVM:-$(PATH=$PATH:/sbin:/usr/sbin ldconfig -p | awk '/libLLVM\.so\.20\.1 /{print $NF; exit}')}
[[ -f $llvm ]] || die 'Need libLLVM 20.1 (Ubuntu package libllvm20)'

if [[ -d $S ]]; then
  [[ -f $S/.bevm-env || -z $(ls -A "$S") ]] || die "$S holds other files. Use a new directory"
fi
mkdir -p "$S"; touch "$S/.bevm-env"
exec 9<"$S/.bevm-env"; flock -n 9 || die "Another prepare.sh is using $S"
stage=$(mktemp -d "$S/.stage-XXXXXX")
trap 'jobs -p | xargs -r kill 2>/dev/null || :; wait; rm -rf "$stage"' EXIT
step() { echo "[$(date +%T)] $*"; }

step blood
# Digest of every file in the 0.0.22 linux-x86_64 release that tools/blood/install.sh verifies.
tree=4211b747e5549ad9f620f1ab16139b1681d27f7b45eefe3d1e7f8732118dcc02
is_blood() {
  [[ -x $1/blood && -z $(find "$1" ! -type f ! -type d -print -quit) ]] &&
    [[ $(cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) == "$tree  -" ]]
}
if [[ ! -e $S/blood ]]; then
  if [[ -z $blood ]]; then
    [[ -z $offline ]] || die 'Offline needs --blood DIR, an unpacked Blood 0.0.22 release'
    blood=$(bash tools/blood/install.sh)
  fi
  cp -R --preserve=mode,timestamps "$blood" "$stage/blood"
  is_blood "$stage/blood" || die "$blood is not the pinned Blood 0.0.22 release"
  mv -T "$stage/blood" "$S/blood"
fi
is_blood "$S/blood" || die "$S/blood differs from the pinned release"

step fixtures
pin() { jq -er "$1" parity/data/release.json; }
if [[ ! -e $S/fixtures.tar.gz ]]; then
  if [[ -z $archive ]]; then
    [[ -z $offline ]] || die 'Offline needs --archive fixtures.tar.gz'
    curl --fail --silent --show-error --location --retry 3 "$(pin .asset)" -o "$stage/fixtures.tar.gz"
    archive=$stage/fixtures.tar.gz
  fi
  echo "$(pin .sha256)  $archive" | sha256sum --check --quiet || die "$archive is not the pinned release"
  if [[ $archive == "$stage"/* ]]; then mv "$archive" "$S/fixtures.tar.gz"; else ln -s "$archive" "$S/fixtures.tar.gz"; fi
fi
echo "$(pin .sha256)  $S/fixtures.tar.gz" | sha256sum --check --quiet || die "$S/fixtures.tar.gz is not the pinned release"

step python
# venv NAME: exactly the wheels in tools/evm/NAME.txt, each checked by SHA-256. No resolver and no source builds.
venv() {
  local name=$1 lock=tools/evm/$1.txt digest
  digest=$(sha256sum < "$lock")
  if [[ ! -e $S/$name ]]; then
    uv venv --quiet --relocatable --no-python-downloads -p 3.12 "$stage/$name"
    uv pip install --quiet $offline --no-deps --only-binary :all: --require-hashes -p "$stage/$name/bin/python" -r "$lock"
    echo "$digest" > "$stage/$name/bevm-lock"
    mv -T "$stage/$name" "$S/$name"
  fi
  [[ -f $S/$name/bevm-lock && $(cat "$S/$name/bevm-lock") == "$digest" ]] || die "$S/$name was not installed from $lock. Move it away and rerun"
  [[ $(uv pip freeze --quiet -p "$S/$name/bin/python" | LC_ALL=C sort) == "$(grep -v '^#' "$lock" | cut -d' ' -f1 | LC_ALL=C sort)" ]] ||
    die "$S/$name differs from its pins"
  uv pip check --quiet -p "$S/$name/bin/python"
}
venv stateenv
venv txenv

# The crates share Cargo's cache lock, so they build in turn, beside the single-threaded extractions.
crate() { # crate MANIFEST_DIR TARGET BINARY
  env -u RUSTFLAGS -u CARGO_ENCODED_RUSTFLAGS -u CARGO_BUILD_TARGET -u RUSTC_WRAPPER CARGO_INCREMENTAL=0 \
    CARGO_TARGET_DIR="$S/$2" cargo build --quiet --release --locked $offline --manifest-path "$1/Cargo.toml"
  [[ -x $S/$2/release/$3 ]] || die "Cargo did not build $3"
}
build() {
  crate adapters/revm target revm-frame
  crate adapters/state/revm state-target state-reference
  crate adapters/precompile pc-target native-precompile
  step 'cargo done'
}

osaka() {
  if [[ ! -e $S/osaka ]]; then
    python3 -I -B adapters/state/extract.py extract "$S/fixtures.tar.gz" "$stage/osaka" >/dev/null
    mv -T "$stage/osaka" "$S/osaka"
  fi
  sha256sum --check --quiet <<X || die "$S/osaka differs from the #21 sample"
ed556d5e1182cb069d2f4e7958c6294007f58b7ff7763f14f0d14217ddb8397a  $S/osaka/inputs.jsonl
99c1a83310fe89dae60b9a135b4ba670e3738f17a94940def79a2bbb798cb75b  $S/osaka/oracle.jsonl
X
  step 'osaka done'
}

corpus() { # corpus FOLDER FORK
  if [[ ! -e $S/$1 ]]; then
    python3 -I -B adapters/state/corpus_freeze.py freeze "$S/fixtures.tar.gz" "$stage/$1" --fork "$2" >/dev/null
    mv -T "$stage/$1" "$S/$1"
  fi
  recorded "$1" "evidence/${2,,}-corpus/summary.json"
  step "$1 done"
}

recorded() { # recorded FOLDER PINS
  jq -er '.sha256 | to_entries[] | "\(.value)  \(.key)"' "$2" > "$stage/${1//\//-}.sha256"
  (cd "$S/$1" && sha256sum --check --quiet "$stage/${1//\//-}.sha256") || die "$S/$1 differs from the recorded corpus"
}

older() {
  if [[ ! -e $S/older ]]; then
    python3 -I -B adapters/state/corpus_freeze.py freeze "$S/fixtures.tar.gz" "$stage/older" --older >/dev/null
    mv -T "$stage/older" "$S/older"
  fi
  local pins
  for pins in evidence/older-forks-corpus/*.json; do recorded "older/$(basename "$pins" .json)" "$pins"; done
  step 'older done'
}

step "cargo, osaka, corpus29, amsterdam${older:+ and older} together"
pids=()
for part in build osaka 'corpus corpus29 Osaka' 'corpus amsterdam Amsterdam' ${older:+"$older"}; do $part & pids+=($!); done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
((!failed)) || die 'A part failed. Fix the cause above and rerun. Finished parts are kept'

step env
{
  echo '# Written by tools/evm/prepare.sh. Source it in bash from a checkout root. Each checkout gets its own Blood caches.'
  printf 'export S=%q BLOOD_LIBLLVM=%q\n' "$S" "$llvm"
  cat <<'X'
[[ -f workspace.blood && -f tools/evm/prepare.sh ]] || { echo 'Source this from the checkout root' >&2; return 1; }
export PATH="$S/blood:$PATH"
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_CALLS=off BLOOD_OFFLINE=1 BLOOD_NO_VERDICT_CACHE=1 BLOOD_CC=clang-18
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON
d=$S/cache-$(basename "$PWD")-$(pwd -P | sha256sum | cut -c1-8)
mkdir -p "$d/cache" "$d/state"
export BLOOD_DB="$d/store" BLOOD_OBJ_CACHE="$d/cache/objs" XDG_CACHE_HOME="$d/cache" XDG_STATE_HOME="$d/state" BLOOD_JOBS=2
export CARGO_TARGET_DIR="$S/target" CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=5
export REVM_FRAME="$S/target/release/revm-frame" BEVM_FRAME="$d/bevm-frame"
framebuild() { blood build bevm_frame.cli.main --release -o "$BEVM_FRAME"; }
X
} > "$stage/env"
if [[ -e $S/env ]]; then
  cmp -s "$stage/env" "$S/env" || die "$S/env differs from the generated file. Move it away and rerun"
else
  mv "$stage/env" "$S/env"
fi
step "ready. From the checkout root: . $S/env"
