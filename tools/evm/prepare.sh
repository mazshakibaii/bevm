#!/usr/bin/env bash
# Prepare the pinned EVM replay dependencies once under an absolute directory S. See docs/evm-replay.md.
# Usage: bash tools/evm/prepare.sh S [--archive FIXTURES.tar.gz] [--blood DIR] [--offline]
# Installs nothing globally. Verifies and keeps finished parts, and refuses to replace anything that differs.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
root=$PWD
die() { echo "prepare: $*" >&2; exit 2; }
usage='Usage: prepare.sh ABSOLUTE_DIR [--archive FIXTURES.tar.gz] [--blood DIR] [--offline]'
[[ ${1:-} == /* ]] || die "$usage"
S=$(realpath -m "$1"); shift
archive='' blood='' offline=''
while (($#)); do
  case $1 in
    --archive) archive=$(realpath -e "${2:?$usage}"); shift 2 ;;
    --blood) blood=$(realpath -e "${2:?$usage}"); shift 2 ;;
    --offline) offline=--offline; shift ;;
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
# Digest of every file in the 0.0.21 linux-x86_64 release that tools/blood/install.sh verifies.
tree=36037e45ca2d336ad270d0cd7a11374663fbf05f7d4f781252fb52ef20e8610d
is_blood() {
  [[ -x $1/blood && -z $(find "$1" ! -type f ! -type d -print -quit) ]] &&
    [[ $(cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum) == "$tree  -" ]]
}
if [[ ! -e $S/blood ]]; then
  if [[ -z $blood ]]; then
    [[ -z $offline ]] || die 'Offline needs --blood DIR, an unpacked Blood 0.0.21 release'
    blood=$(bash tools/blood/install.sh)
  fi
  cp -R --preserve=mode,timestamps "$blood" "$stage/blood"
  is_blood "$stage/blood" || die "$blood is not the pinned Blood 0.0.21 release"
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
# venv NAME PIN...: exact versions, wheels only, no resolver.
venv() {
  local name=$1 want; shift
  want=$(printf '%s\n' "$@" | LC_ALL=C sort)
  if [[ ! -e $S/$name ]]; then
    uv venv --quiet --relocatable --no-python-downloads -p 3.12 "$stage/$name"
    uv pip install --quiet $offline --no-deps --only-binary :all: -p "$stage/$name/bin/python" "$@"
    mv -T "$stage/$name" "$S/$name"
  fi
  [[ $(uv pip freeze -p "$S/$name/bin/python" | LC_ALL=C sort) == "$want" ]] || die "$S/$name differs from its pins"
  uv pip check --quiet -p "$S/$name/bin/python"
}
common='rlp|eth-utils|eth-typing|pycryptodome|typing-extensions|toolz|cytoolz|pydantic|pydantic-core|annotated-types|typing-inspection'
pins() { grep -E "^($1)==" experiments/dvp/requirements.txt; }
mapfile -t state < <(pins "$common|trie|eth-hash|hexbytes|sortedcontainers|lru-dict")
# adapters/tx pins its own eth-keys, eth-hash and rlp. The rest come from the same list as stateenv.
mapfile -t tx < <({ sed 's/\[.*\]//' adapters/tx/requirements.txt; pins "$common"; } | sort -u)
venv stateenv "${state[@]}"
venv txenv "${tx[@]}"

# The crates share Cargo's cache lock, so they build in turn, beside the two single-threaded extractions.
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

corpus() {
  if [[ ! -e $S/corpus29 ]]; then
    python3 -I -B adapters/state/corpus_freeze.py freeze "$S/fixtures.tar.gz" "$stage/corpus29" >/dev/null
    mv -T "$stage/corpus29" "$S/corpus29"
  fi
  # Digests from evidence/osaka-corpus/report.md.
  sha256sum --check --quiet <<X || die "$S/corpus29 differs from the recorded corpus"
f7ea61d9c4bfbd0bc8b82c3940c75fab05783d6228db40bdcb6e1283a96985fc  $S/corpus29/inputs.jsonl
10757da2e6207c9003d36c8abb7e76c8ed47c74febfe9f49dd547f60993a61a3  $S/corpus29/oracle.jsonl
976c2dc9299040c193377d7bfdde28aa116260758e40eeddabd9b26f17837162  $S/corpus29/manifest.jsonl
X
  step 'corpus29 done'
}

step 'cargo, osaka and corpus29 together'
pids=()
for part in build osaka corpus; do "$part" & pids+=($!); done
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
framebuild() { blood build bevm.cli.main --release -o "$BEVM_FRAME"; }
X
} > "$stage/env"
if [[ -e $S/env ]]; then
  cmp -s "$stage/env" "$S/env" || die "$S/env differs from the generated file. Move it away and rerun"
else
  mv "$stage/env" "$S/env"
fi
step "ready. From the checkout root: . $S/env"
