#!/usr/bin/env bash
# Install bevm_native from a local Git clone of the committed revision into an outside project, and run that: test.sh NEW_DIR
# Needs Blood 0.0.22, its linker and Git. Unlike the other tests it links the committed archive and builds no C or C++.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
[[ $# == 1 && ! -e $1 ]] || { echo 'usage: test.sh NEW_DIR' >&2; exit 2; }
mkdir -p "$1/app"
work=$(cd "$1" && pwd)
. "$root/standalone/direct/env.sh"
# This store and package cache are empty. The first makes the package travel through Git, the second allows that.
unset BLOOD_OFFLINE
export BLOOD_PKG_CACHE=$work/pkgs BLOOD_PKG_ALLOW_LOCAL=1 # The packages beside bevm_native come from the same file:// address.

rev=$(git -C "$root" rev-parse HEAD)
git clone --quiet --bare --no-local "$root" "$work/bevm.git"
cp "$here/main.blood" "$work/app/"
cat > "$work/app/package.blood" <<'P'
Package {
    name: "consumer"
    entry: "consumer.main"
    toolchain: "0.0.22"
}
P
cd "$work/app"
# The package may link C code, but neither it nor what it depends on may ask for a capability.
blood pkg add "file://$work/bevm.git" --rev "$rev" --path standalone/bevm_native --allow-ffi >&2
cat package.blood package.lock >&2
blood check >&2
blood build consumer.main --release -o "$work/consumer" >&2
# Nothing from the host but glibc, and no environment.
if ldd "$work/consumer" | grep -vE 'linux-vdso|ld-linux|lib(c|m|dl|pthread)\.so'; then echo 'It loads another library' >&2; exit 1; fi
# The guides promise that glibc 2.38 is enough.
glibc=$(objdump -T "$work/consumer" | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1)
[[ $(printf '%s\n' "$glibc" GLIBC_2.38 | sort -V | tail -1) == GLIBC_2.38 ]] || { echo "It needs $glibc" >&2; exit 1; }
[[ $(env -i "$work/consumer") == ok ]]
echo 'ok 1 passed'
