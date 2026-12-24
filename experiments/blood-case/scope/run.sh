#!/usr/bin/env bash
# Usage: run.sh [HOST_RS]. Expected values below are hand-worked, not read from a run.
set -u
cd "$(dirname "$0")"
host=${1:-host.rs}
s04=../../controls
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fails=0
rc() { rustc --edition 2024 "$@"; }
say() { [ "$2" = "$3" ] && r=ok || { r=FAIL; fails=$((fails + 1)); }; echo "$r $1: want $2, got $3"; }

# build SOURCE HOST_RS TAG_TO_DROP -> "slot=N", or the distinct error codes (or the message where rustc gives no code)
build() {
    local d; d=$(mktemp -d -p "$tmp")
    rc --crate-type rlib --crate-name host "$2" -o "$d/libhost.rlib" 2>"$d/log" || { echo "host broken"; return; }
    grep -v "//@$3" "$1" >"$d/frame.rs"
    if rc --crate-type rlib --crate-name frame "$d/frame.rs" --extern host="$d/libhost.rlib" -o "$d/libframe.rlib" 2>"$d/log"; then
        rc main.rs --extern host="$d/libhost.rlib" --extern frame="$d/libframe.rlib" -L "$d" -o "$d/main" 2>"$d/log" || { echo "main broken"; return; }
        "$d/main"
    else
        grep -E '^error' "$d/log" | grep -v 'aborting due' | sed -E 's/^error\[(E[0-9]+)\].*/\1/; s/^error: //' | sort -u | paste -sd, -
        [ -z "${VERBOSE:-}" ] || cat "$d/log" >&2
    fi
}
valid()  { say "$1 valid" "$2" "$(build cases/$1.rs "$host" mutant)"; }
reject() { say "$1 mutant" "$2" "$(build cases/$1.rs "$host" valid)"; }

rustc --version
say "S04 X3 valid" slot=42 "$(build $s04/cases/X3.rust_typestate.txt $s04/rust/host/src/lib.rs mutant)"
say "S04 X3 mutant" slot=10 "$(build $s04/cases/X3.rust_typestate.txt $s04/rust/host/src/lib.rs valid)"

valid forgot_child slot=42;             reject forgot_child E0308
valid forgot_grandchild slot=42;        reject forgot_grandchild E0308
valid discard_child slot=10
valid discard_grandchild slot=20
valid reused_child slot=42;             reject reused_child E0382
valid raw_open slot=42;                 reject raw_open E0624
valid swapped_proof slot=42;            reject swapped_proof "lifetime may not live long enough"
echo "failures=$fails"
[ "$fails" -eq 0 ]
