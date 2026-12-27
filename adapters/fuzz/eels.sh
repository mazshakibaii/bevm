#!/usr/bin/env bash
# Fetch the Execution Layer Specification at the commit of the pinned tests, with its libraries, for eels.py.
#   bash adapters/fuzz/eels.sh NEW_DIR; then EELS=NEW_DIR bash adapters/fuzz/run.sh ...
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ $# == 1 && ! -e $1 ]] || { sed -n 2,3p "$0" >&2; exit 2; }
mkdir -p "$1/source"
cd "$1"
git init -q source
git -C source fetch -q --depth 1 https://github.com/ethereum/execution-specs 391d8a05d5cb182542ac7e7330c858b6ee03f990
git -C source checkout -q FETCH_HEAD
# Not in source, whose pyproject.toml asks for a newer uv.
uv venv -q --no-python-downloads -p 3.12 env
uv pip install -q --no-deps --only-binary :all: --require-hashes -p env/bin/python -r "$here/eels.txt"
uv pip check -q -p env/bin/python
