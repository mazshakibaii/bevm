#!/usr/bin/env bash
# Check the crypto precompiles and key recovery of bevm_native: test.sh NEW_DIR
# Needs what build.sh needs, and Python and a download of the vectors for the test only. BEVM_VECTORS names a directory that keeps them.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$here/../.." && pwd)
mkdir -- "${1:?Usage: test.sh NEW_DIR}"
work=$(cd "$1" && pwd)

# go-ethereum v1.17.12. Its P-256 set includes Wycheproof's.
geth=https://raw.githubusercontent.com/ethereum/go-ethereum/d3ba1c855165511672968a391c4b51dbfc8db3a0/core/vm/testdata/precompiles
vectors=${BEVM_VECTORS:-$work/geth}
mkdir -p "$vectors"
while read -r sum name; do
  pin="$sum  $vectors/$name.json"
  sha256sum --check --status <<< "$pin" 2> /dev/null || curl -fsSL --retry 3 "$geth/$name.json" -o "$vectors/$name.json"
  sha256sum --check --quiet <<< "$pin"
done <<'SUMS'
58c02c28fbe2739e13d77444fa6cd44b1109b3eed6a92926681bcbf032576e7d ecRecover
b66970a383617ebbd036460547e555967b1ce953e3d2a2f5969d5fdff1719983 modexp_eip7883
1a53af443a6312e1d5ffb4f6185de8a80ba090aca00f154b6cabea74ee1c1f69 blake2F
a0c8bd027888d6e3a098c1c4b98483ae26e5480e93011337add3ad2370abcb70 fail-blake2f
72be71957c3e4292d874b3e2a6a2fc2142524433b01cb9a9552b9bb2528c214d p256Verify
SUMS

. "$root/standalone/direct/probe.sh"
python3 -B -I "$here/tests/check.py" "$work/probe" "$vectors"
