#!/usr/bin/env bash
# replay.sh ARCHIVE NEW_DIR: run every Amsterdam blockchain test of the pinned archive through host.blood and compare.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) root=$(cd "$(dirname "$0")/../.." && pwd) archive=$(realpath "$1")
mkdir "$2"; out=$(realpath "$2")
echo "46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24  $archive" | sha256sum -c -
mkdir -p "$out"/{data,ws/core/blockhost,ws/standalone,store/state}
tar -xzOf "$archive" fixtures/.meta/index.json > "$out/data/index.json"
python3 -I "$here/select_tests.py" "$archive" "$out/data/index.json" "$out/data/tests.jsonl"
cp -r "$root"/core/{bevm,eth_tx} "$out/ws/core/"; cp -r "$root/standalone/bevm_native" "$out/ws/standalone/"
rm -f "$out"/ws/core/{bevm,eth_tx}/*_tests.blood
cp "$root/workspace.blood" "$out/ws/"; cp "$here/host.blood" "$out/ws/core/blockhost/"
cat > "$out/ws/core/blockhost/package.blood" <<'P'
Package {
    name: "blockhost"
    entry: "blockhost.main"
    deps: [
        Dep { name: "bevm" }
        Dep { name: "bevm_native", allow_ffi: true }
    ]
    caps: [.Stdio]
}
P
export BLOOD_DB=$out/store/db BLOOD_OBJ_CACHE=$out/store/objs XDG_CACHE_HOME=$out/store XDG_STATE_HOME=$out/store/state
(cd "$out/ws" && blood build blockhost.main --release -o "$out/blockhost")
for shard in 0 1; do python3 -I "$here/compare.py" "$out/data/tests.jsonl" "$out/blockhost" "$out/$shard" $shard 2 > "$out/$shard.txt" & done
wait %1 && wait %2
python3 -I - "$out"/{0,1}.json <<'P' | tee "$out/counts.txt"
import collections, json, sys
n = collections.Counter()
for path in sys.argv[1:]: n.update(json.load(open(path)))
for key, count in sorted(n.items()): print(count, key)
P
