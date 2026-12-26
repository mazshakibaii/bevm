#!/usr/bin/env bash
# Time the Blood edit loop: build-loop.sh NEW_DIR. See build-loop.md for the environment.
# Builds a scratch copy of HEAD with new stores for each sample. The checkout is only read.
set -euo pipefail
[ $# = 1 ] && [ ! -e "$1" ] || { echo "usage: build-loop.sh NEW_DIR" >&2; exit 2; }
root=$(cd "$(dirname "$0")/../.." && pwd)
if [ -n "${S:-}" ] && [ -f "$S/env" ]; then . "$S/env"; fi
samples=${SAMPLES:-3}
die() { echo "FAIL: $*" >&2; exit 1; }
command -v blood >/dev/null || die "no blood on PATH, see tools/blood/install.sh"
mkdir -p "$1"; out=$(cd "$1" && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
export BLOOD_JOBS="${BLOOD_JOBS:-2}" BLOOD_CC="${BLOOD_CC:-clang-18}"
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON

timed() { # STEP FILE COMMAND...: one row, with a disposable stripped copy for its size
    local step=$1 file=$2 a b; shift 2
    a=$(date +%s%N); "$@" >"$tmp/log" 2>&1 || { cat "$tmp/log" >&2; die "$step"; }; b=$(date +%s%N)
    strip -o "$tmp/stripped" "$file"
    printf '%s\t%s\t%s\t%d.%03d\t%s\t%s\t%s\t%s\n' "$n" "$step" "$(basename "$file")" \
        $(((b - a) / 1000000000)) $(((b - a) / 1000000 % 1000)) \
        "$(stat -c %s "$file")" "$(stat -c %s "$tmp/stripped")" "$(cut -d" " -f1 /proc/loadavg)" "$(sha "$file")" | tee -a "$out/build-loop.tsv"
}
sha() { sha256sum "$1" | cut -d' ' -f1; }
build() { (cd "$src" && blood build "${1/#eth_*/${1}_cli}.cli.main" --release -o "$bin/$1"); } # eth_tx and eth_trie are libraries
clean() { (cd "$tmp/empty" && env -i "$@"); } # no environment, empty directory
usage() { # TEXT: bevm-tx with a bad argument prints this and exits 2
    local got code=0; got=$(clean "$bin/bevm_tx" bad 2>&1) || code=$?
    [ "$code" = 2 ] && [ "$got" = "$1" ] || die "bevm_tx launch: exit $code, $got"
}
launch() { # Expected values are the published empty trie root and empty list hash, and EIP-2718's bar on type 0
    usage 'usage: bevm-tx [--native] < cases.jsonl'
    [ "$(echo '{"id":"e","post":{},"logs":[]}' | clean "$bin/eth_trie")" = '{"id":"e","stateRoot":"0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421","logsHash":"0x1dcc4de8dec75d7aab85b567b6ccd41ad312451b948a7413f0a142fd40d49347"}' ] || die "eth_trie launch"
    [ "$(echo '{"txbytes":"0x00"}' | clean "$bin/eth_tx")" = '{"status":"invalid","error":"TransactionException.TYPE_NOT_SUPPORTED"}' ] || die "eth_tx launch"
}

mkdir "$tmp/empty"
printf 'sample\tstep\tbinary\tseconds\tbytes\tstripped\tload1\tsha256\n' | tee "$out/build-loop.tsv"
for n in $(seq "$samples"); do
    src=$tmp/$n/src bin=$tmp/$n/bin; mkdir -p "$src" "$bin" "$tmp/$n/cache" "$tmp/$n/state" "$tmp/$n/home"
    git -C "$root" archive HEAD workspace.blood core | tar -x -C "$src"
    export BLOOD_DB=$tmp/$n/store BLOOD_OBJ_CACHE=$tmp/$n/cache/objs XDG_CACHE_HOME=$tmp/$n/cache XDG_STATE_HOME=$tmp/$n/state HOME=$tmp/$n/home
    for p in bevm_tx eth_tx eth_trie; do timed cold "$bin/$p" build "$p"; done
    launch
    first=$(sha "$bin/bevm_tx")
    timed nochange "$bin/bevm_tx" build bevm_tx
    [ "$(sha "$bin/bevm_tx")" = "$first" ] || die "no-change build differs"
    rm "$bin/bevm_tx"
    timed relink "$bin/bevm_tx" build bevm_tx
    [ "$(sha "$bin/bevm_tx")" = "$first" ] || die "relinked build differs"
    cli=$src/core/bevm_tx/cli.blood
    cp "$cli" "$tmp/cli"
    sed -i 's/usage: bevm-tx /usage: bevm-tx edited /' "$cli"
    timed edit "$bin/bevm_tx" build bevm_tx
    [ "$(sha "$bin/bevm_tx")" != "$first" ] || die "the edit did not change the binary"
    usage 'usage: bevm-tx edited [--native] < cases.jsonl'
    cp "$tmp/cli" "$cli"
    timed restore "$bin/bevm_tx" build bevm_tx
    [ "$(sha "$bin/bevm_tx")" = "$first" ] || die "restored build differs"
    launch
done
cp -r "$bin" "$out/bin" # the last restored set, for tests
