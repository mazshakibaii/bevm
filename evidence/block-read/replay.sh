#!/usr/bin/env bash
# replay.sh CORPUS NEW_DIR: read every block of the corpus that adapters/block/freeze.py wrote, and check its header.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) root=$(cd "$(dirname "$0")/../.." && pwd)
corpus=$(realpath "$1"); mkdir "$2"; out=$(realpath "$2")
mkdir -p "$out/ws/core/readhost"
cp -r "$root"/core/{bevm,bevm_block,eth_trie,eth_tx} "$out/ws/core/"
rm -f "$out"/ws/core/*/*_tests.blood
echo 'Workspace { members: ["core/*"], toolchain: "0.0.22" }' > "$out/ws/workspace.blood"
cp "$here/host.blood" "$out/ws/core/readhost/"
cat > "$out/ws/core/readhost/package.blood" <<'P'
Package {
    name: "readhost"
    entry: "readhost.main"
    deps: [Dep { name: "bevm" }, Dep { name: "bevm_block" }]
    caps: [.Stdio]
}
P
export BLOOD_DB=$out/store/db BLOOD_OBJ_CACHE=$out/store/objs
(cd "$out/ws" && blood build readhost.main --release -o "$out/host")
python3 -B "$here/compare.py" "$root" "$corpus" "$out/host" | tee "$out/blocks.json"
