#!/usr/bin/env bash
# S=PREPARED_DIR replay.sh NEW_DIR: check core/bevm_block/roots.blood against the pinned archive and both state corpora.
# Source the prepared env first, see docs/evm-replay.md.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) root=$(cd "$(dirname "$0")/../.." && pwd)
mkdir "$1"; out=$(realpath "$1")
echo "46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24  $S/fixtures.tar.gz" | sha256sum -c -
mkdir -p "$out"/{bin,ws/core/rootshost}
cp -r "$root"/core/{bevm,bevm_block,bevm_tx,eth_trie,eth_trie_cli,eth_tx,eth_tx_cli} "$out/ws/core/"
rm -f "$out"/ws/core/*/*_tests.blood
echo 'Workspace { members: ["core/*"], toolchain: "0.0.22" }' > "$out/ws/workspace.blood"
cp "$here/host.blood" "$out/ws/core/rootshost/"
cat > "$out/ws/core/rootshost/package.blood" <<'P'
Package {
    name: "rootshost"
    entry: "rootshost.main"
    deps: [Dep { name: "bevm" }, Dep { name: "bevm_block" }]
    caps: [.Env, .Stdio]
}
P
export BLOOD_DB=$out/store/db BLOOD_OBJ_CACHE=$out/store/objs
(cd "$out/ws" && blood build rootshost.main --release -o "$out/bin/host" && blood build eth_tx_cli.cli.main --release -o "$out/bin/eth-tx" &&
  blood build eth_trie_cli.cli.main --release -o "$out/bin/eth-trie")

python3 -I "$here/compare.py" blocks "$S/fixtures.tar.gz" "$out/bin/host" | tee "$out/blocks.json"

# The harness of docs/evm-replay.md, with the host in the place of bevm-tx.
cd "$root"
quote() { python3 -c 'import shlex, sys; print(shlex.join(sys.argv[1:]))' "$@"; }
bridge=$(quote python3 -B adapters/precompile/bridge.py --engine "$(quote "$out/bin/host" --native)" \
  --backend "$S/pc-target/release/native-precompile" --timeout 55)
for corpus in osaka:corpus29 amsterdam:amsterdam; do
  name=${corpus%:*} cases=$S/${corpus#*:}
  python3 -B adapters/state/corpus_score.py "$cases" --pins "evidence/$name-corpus/summary.json" \
    --engine "$(quote "$S/txenv/bin/python" -B adapters/state/blood.py --timeout 60 --decoder "$out/bin/eth-tx" --engine "$bridge")" \
    --roots "$(quote "$S/stateenv/bin/python" -B adapters/state/roots.py)" --check-roots "$out/bin/eth-trie" \
    --batch 512 --jobs 4 --timeout 130 --isolate 300 --out "$out/$name.jsonl" --summary "$out/$name.json" > "$out/$name.log" 2> "$out/$name.roots"
  python3 -I "$here/compare.py" states "$cases" "$out/$name.roots" "$out/bin/host" | tee "$out/$name-roots.json"
done
