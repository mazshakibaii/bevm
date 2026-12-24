#!/usr/bin/env bash
# Give clang-18 the GCC startup objects used for engine.sha256, without changing the host.
# Called by verify.sh --pin-linker in a new directory outside the checkout.
set -euo pipefail
dir=${1:?Usage: pin-linker.sh NEW_DIR}
mkdir -- "$dir"
cd "$dir"
# SHA-256 from the signed noble-updates/main amd64 index at this snapshot.
url=https://snapshot.ubuntu.com/ubuntu/20260901T000000Z/pool/main/g/gcc-13
curl -fsSL --retry 3 "$url/libgcc-13-dev_13.3.0-6ubuntu2~24.04.1_amd64.deb" -o gcc.deb
echo 'cd689db2691edaa10f37329307292796bb599e722e0505c79e14caaa1fe9a93a  gcc.deb' | sha256sum --check
dpkg-deb --extract gcc.deb .
# Blood 0.0.22 auto-selects LLD for drivers named clang or clang-*. A neutral
# name keeps the link with Clang, where we explicitly select GNU ld.bfd.
cat >bevm-cc <<'WRAPPER'
#!/bin/sh
exec /usr/bin/clang-18 -fuse-ld=bfd --gcc-install-dir="${0%/*}/usr/lib/gcc/x86_64-linux-gnu/13" "$@"
WRAPPER
chmod +x bevm-cc
