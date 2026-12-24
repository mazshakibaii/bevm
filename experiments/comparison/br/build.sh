#!/bin/sh
set -eu
cd "$(dirname "$0")"
exec rustc --edition 2024 --crate-name warmth -D warnings \
    -C opt-level=3 -C codegen-units=1 -C panic=abort -C strip=symbols \
    -o "$1" main.rs
