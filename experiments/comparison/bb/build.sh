#!/bin/sh
# Usage: ./build.sh ABS_OUTPUT_PATH
set -eu
cd "$(dirname "$0")"
exec blood build warmth.main --release -o "$1"
