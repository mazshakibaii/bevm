#!/bin/sh
# Public checks; expected values are worked by hand from the command rules.
set -eu
cd "$(dirname "$0")"
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
./build.sh "$dir/warmth"
n=0
fail=0
check() {
    n=$((n + 1))
    got=$("$dir/warmth" "$1") || got="exit $?"
    if [ "$got" != "$2" ]; then
        echo "FAIL $1: expected $2, got $got"
        fail=$((fail + 1))
    fi
}
check A0BA1DA1A1 5400
check A0 100
check A7 2600
check A7A7 2700
check X 0
check BCBD 0
check BA1CA1 2700
check BA1DA1 5200
check BBA1CDA1 5200
check BBA1DCA1 5200
check BA2BA1DA2CA2A1 8000
check A1BA1DA1 2800
check A1XA1A0 5300
check BBBBA3CCCCA3 2700
check BBBBA3CCCDA3 5200
check BA1CBA2DA1A2 7900
check A0A1A2A3A4A5A6A7 18300
check Q1Q1A1Q1 7900
check Q0 100
check BA1Q1DQ1 5300
check BA1CQ1 2700
check BQ1CA1 5200
check A1XQ1 5200
echo "$((n - fail))/$n passed"
[ "$fail" -eq 0 ]
