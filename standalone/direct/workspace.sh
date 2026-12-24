#!/usr/bin/env bash
# Assemble the standalone workspace in a new directory: workspace.sh NEW_DIR
# The engine, the bevm_native package with its archive built from source, the program and the test programs.
set -euo pipefail
standalone=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
root=$(dirname "$standalone")
[[ $# == 1 ]] || { echo 'usage: workspace.sh NEW_DIR' >&2; exit 2; }
[[ ! -e $1 ]] || { echo "$1 exists" >&2; exit 1; }
mkdir -p "$1/core" "$1/standalone/signed" "$1/standalone/probe"
dir=$(cd "$1" && pwd)

cp -r "$root/core/bevm" "$root/core/eth_tx" "$dir/core/"
cp -r "$standalone/bevm_native" "$dir/standalone/"
bash "$standalone/bevm_native/native/build.sh" "$dir/standalone/bevm_native/native" >&2
cp "$standalone"/{direct,curves}/*_tests.blood "$dir/standalone/bevm_native/"
cp "$standalone"/signed/signed{,_cli}{,_tests}.blood "$dir/standalone/signed/"
cp "$standalone/signed/signed_wire.blood" "$dir/core/bevm/"
cp "$standalone/tests/probe.blood" "$dir/standalone/probe/"
package() { # NAME ENTRY
  cat <<P
Package {
    name: "$1"
    entry: "$2"
    deps: [
        Dep { name: "bevm", caps: [.Env, .Stdio] }
        Dep { name: "bevm_native", caps: [.Env, .Stdio], allow_ffi: true }
    ]
    caps: [.Env, .Stdio]
}
P
}
package bevm_signed bevm_signed.cli.main > "$dir/standalone/signed/package.blood"
package bevm_probe bevm_probe.main > "$dir/standalone/probe/package.blood"
sed 's#"standalone/bevm_native"#"standalone/*"#' "$root/workspace.blood" > "$dir/workspace.blood"
