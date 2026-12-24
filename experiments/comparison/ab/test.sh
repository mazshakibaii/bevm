#!/bin/sh
# Usage: ./test.sh ABS_BINARY_PATH. Expected values are worked out by hand.
bin=$1
bad=0
n=0
is() {
    n=$((n + 1))
    if ! got=$("$bin" "$1") || [ "$got" != "$2" ]; then
        echo "FAIL $1: want $2, got $got"
        bad=1
    fi
}
is W07BW09R0DR0XR0 970
is W07 -
is BC -
is R0R1R2R3 0000
is W01W12W23W34R0R1R2R3 1234
is W05BR0W06CR0 56
is W01BW02BW03CR0DR0 31
is W01BW02BW03DR0CR0 22
is W01BBBBW19W08R0CR0CR1CR0CR0R1 889889
is W31BW32BW33BW34BW35R3DR3DR3DR3DR3 54321
is W24BW25CXR2BR2W26DR2 000
is W01BW02DBR0CR0 11
is W07BT0DR0 77
is W07BT0CR0 70
is W15T1R1T1 500
is W09BBT0CR0DR0 909
is W01W12T0R1R0 120
is T3 0
[ "$bad" = 0 ] && echo "ok $n"
exit "$bad"
