#!/usr/bin/env bash
# replay.sh CORPUS CASES NEW_DIR: count what RULE.md says, with a copy of the engine that mark.py changed.
# CORPUS is what adapters/block/freeze.py wrote, and CASES the cases directory of experiments/blocks/geth/run.sh. Needs blood on the
# path, Clang 18, Python 3 and valgrind.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) root=$(cd "$(dirname "$0")/../.." && pwd)
corpus=$(realpath "$1") cases=$(realpath "$2"); mkdir "$3"; out=$(realpath "$3") ws=$out/ws
(cd "$cases" && sha256sum --check --quiet "$root/experiments/blocks/geth/SHA256SUMS")
mkdir -p "$ws"/{core,standalone} "$out/store"
cp -r "$root"/core/{bevm,bevm_block,eth_modexp,eth_trie,eth_tx} "$ws/core/"
cp -r "$root"/standalone/{bevm_native,block} "$ws/standalone/"
cp "$root/workspace.blood" "$ws/"
python3 -B "$here/mark.py" "$ws/core"
# The readers of the block program, without its main.
sed -i '/^\/\/\/ Exit status 2 after/,$d' "$ws/standalone/block/cli.blood"
sed -i 's/caps: \[.Stdio\]/caps: [.Env, .Stdio]/' "$ws/standalone/block/package.blood"
cp "$here/count.blood" "$ws/standalone/block/"
export BLOOD_DB=$out/store/db BLOOD_OBJ_CACHE=$out/store/objs BLOOD_CC=${BLOOD_CC:-clang-18}
(cd "$ws" && blood build bevm_block_cli.main --release -o "$out/count")
python3 -B "$root/experiments/workloads/fixtures/generate.py" "$out/workloads"
python3 -B "$here/tally.py" "$out/count" "$corpus" "$cases" "$out/workloads" "$out/figures.json"
# The second block of a run, without and with 100 more copies of every code.
for name in mixed spread; do
  for copies in 0 100; do
    for rounds in 1 2; do
      got[rounds]=$(valgrind --tool=callgrind --callgrind-out-file=/dev/null "$out/count" $rounds $copies < "$out/$name.line" 2>&1 |
        sed -n 's/.*Collected : //p')
    done
    echo "$name, $copies more copies: $((got[2] - got[1])) instructions"
  done
done | tee "$out/work.txt"
