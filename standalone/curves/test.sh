#!/usr/bin/env bash
# Builds the BN254 group and tests it. usage: test.sh NEW_DIR
# Source the env from tools/evm/prepare.sh first. Its $S has the frozen EELS fixtures and a Python with keccak.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && $1 == /* && ! -e $1 ]] || { echo 'usage: test.sh NEW_DIR, absolute and absent' >&2; exit 2; }
work=$1 ws=$1/ws
mkdir -p "$ws/bevm/probe" "$ws/bevm/native"
# Fixed name and hash from parity/data/release.json, checked by tools/evm/prepare.sh.
tar xzf "$S/fixtures.tar.gz" -C "$work" --wildcards 'fixtures/state_tests/for_osaka/byzantium/eip19[67]*' & unpack=$!

"$here/build.sh" "$work/lib"
cp "$root"/core/bevm/*.blood "$work/lib/curves.blood" "$here/curves_tests.blood" "$ws/bevm/"
cp "$here/tests/probe.blood" "$ws/bevm/probe/"
# Blood links only from inside a package.
libs=
for archive in "$work/lib/libbevm_curves.a" $(<"$work/lib/curves.libs"); do
    cp "$archive" "$ws/bevm/native/libtest_$(basename "$archive" | sed 's/^lib//')"
    libs+="\"test_$(basename "$archive" .a | sed 's/^lib//')\", "
done
cat > "$ws/bevm/package.blood" <<P
Package {
    name: "bevm"
    version: "0.0.1"
    entry: "bevm.curves_probe.main"
    caps: [.Env, .Stdio]
    ffi: Ffi { symbols: ["bevm_curves_*"], linux: Link { libs: [${libs%, }], lib_dirs: ["native"] } }
}
P
printf 'Workspace {\n    members: ["bevm"]\n    toolchain: "0.0.21"\n}\n' > "$ws/workspace.blood"
export BLOOD_DB="$work/store" BLOOD_OBJ_CACHE="$work/objs"
cd "$ws"
blood check
blood lint bevm/curves.blood bevm/curves_tests.blood bevm/probe/probe.blood # The rest of the engine is unused here
blood test bevm/curves_tests.blood --engine native | tee "$work/blood.log"
unit=$(sed -n 's/^ok .* executed=\([0-9]*\) passed=\1 failed=0 skipped=0 refused=0$/\1/p' "$work/blood.log")
[[ $unit -gt 0 ]]
blood build bevm.curves_probe.main --release -o "$work/probe"
if ldd "$work/probe" | grep -E 'stdc\+\+|gcc_s'; then echo 'The C++ runtime is not static' >&2; exit 1; fi
wait "$unpack"
"$S/stateenv/bin/python" -I -B "$here/tests/vectors.py" "$work/probe" \
    "$work/fixtures/state_tests/for_osaka/byzantium" | tee "$work/eels.log"
eels=$(sed -n 's|^EELS cases: \([0-9]*\)/\1 .*|\1|p' "$work/eels.log")
echo "ok $((unit + eels)) passed"
