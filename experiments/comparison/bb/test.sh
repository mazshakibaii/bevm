#!/bin/sh
# Public checks. Expected totals are hand-derived literals from the brief's rules.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
./build.sh "$tmp/warmth"
fails=0
t() {
    got=$("$tmp/warmth" "$1") || got="exit $?"
    if [ "$got" != "$2" ]; then
        echo "FAIL $1: expected $2, got $got"
        fails=$((fails + 1))
    fi
}
t A0BA1DA1A1 5400
t A0 100
t A7 2600
t BC 0
t X 0
t BA1CA1 2700
t BA0DA0 200
t BBA1CDA1 5200
t BBA1DA1CA1 5300
t A1BA1DA1 2800
t A1XA1A0 5300
t BA2CXA2 5200
t BA1BA2BA3BA4CCCCA1A2A3A4 10800
t BA1BA2BA3BA4CCCDA1A2A3A4 20800
t BA1DBA2CA1A2 7900
t Q1Q1A1Q1 7900
t Q0 100
t Q7 2600
t BQ1CA1 5200
t BA1Q1DQ1 5300
t BA1CQ1 2700
t A1XQ1Q0 5300
[ "$fails" -eq 0 ] || exit 1
echo "22 cases passed"
