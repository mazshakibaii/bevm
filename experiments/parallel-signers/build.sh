#!/usr/bin/env bash
# Build the three programs as NEW_DIR/{bevm,revm,before}: those of experiments/blocks with programs.patch, from HEAD, and BEVM as it was at
# BEFORE, unpatched. Usage: build.sh ABSOLUTE_NEW_DIR BEFORE_COMMIT. Needs what the build scripts of experiments/blocks need.
set -euo pipefail
[[ $# == 2 && $1 == /* ]] || { echo 'Usage: build.sh ABSOLUTE_NEW_DIR BEFORE_COMMIT' >&2; exit 2; }
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
out=$1 parts=(workspace.blood core standalone/bevm_native experiments/blocks tools/blood)
mkdir "$out" "$out"/{now,then}
git archive HEAD "${parts[@]}" | tar -x -C "$out/now"
git archive "$2" "${parts[@]}" | tar -x -C "$out/then"
git show HEAD:experiments/parallel-signers/programs.patch | patch --directory="$out/now/experiments/blocks" --strip=1 --fuzz=0
bash "$out/now/experiments/blocks/blood/build.sh" "$out/build-bevm"
bash "$out/now/experiments/blocks/revm/build.sh" "$out/build-revm"
bash "$out/then/experiments/blocks/blood/build.sh" "$out/build-before"
mv "$out/build-bevm/bevm-blocks" "$out/bevm"
mv "$out/build-revm/revm-blocks" "$out/revm"
mv "$out/build-before/bevm-blocks" "$out/before"
rm -rf "$out"/{now,then,build-bevm,build-revm,build-before}
(cd "$out" && sha256sum bevm revm before | tee SHA256SUMS)
