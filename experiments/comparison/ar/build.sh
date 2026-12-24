#!/bin/sh
# Usage: ./build.sh ABS_OUTPUT_PATH
set -eu
out=${1:?usage: build.sh ABS_OUTPUT_PATH}
cd "$(dirname "$0")"
set -- rustc --edition 2021 --crate-name transient -D warnings \
  -C opt-level=3 -C codegen-units=1 -C panic=abort -C strip=symbols -o "$out" main.rs
if taskset -c 0-5 true 2>/dev/null; then set -- taskset -c 0-5 "$@"; fi
exec "$@"
