#!/bin/sh
# Builds the CLI and checks hand-derived EIP-1153 scope cases.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
./build.sh "$tmp/ar"
fail=0
check() {
  if got=$("$tmp/ar" "$1") && [ "$got" = "$2" ]; then return; fi
  echo "FAIL $1: expected $2, got $got"
  fail=1
}
check W07BW09R0DR0XR0 970
check W07 -
check X -
check BD -
check R0R1R2R3 0000
check W01W12W23W34R3R2R1R0 4321
check W05BR0W06CR0 56
check W01BW02BW03CR0DR0 31
check W01BW02BW03DR0CR0 22
check W01BW02CBW03DR0 2
check BW11BW22BW33BW04R0CR0CR3CR2CR0R1R2R3 44324123
check W38XR3BR3W34DR3 000
check W07BT0DR0 77
check T0 0
check W25T2T2R2 500
check W07W18T0R1R0 780
check W07BT0CR0 70
check W07BBT0CR0DR0 707
check W07T0W03R0XT0 730
[ "$fail" = 0 ] && echo "ok"
