#!/usr/bin/env bash
# Install the committed `bevm` into a copy of examples/embed, as an outside project would, and compare what it prints.
# It clones HEAD and gives only that clone the release tag, so it needs neither the published tag nor GitHub.
# Usage: bash tools/ci/embed.sh. Needs Clang 16+. The compiler's installer downloads the pinned release.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ -z $(git status --porcelain core examples/embed) ]] || { echo 'Commit core and examples/embed first. This checks HEAD' >&2; exit 2; }
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/cache" "$temp/state"
# XDG_CACHE_HOME does not move native objects in 0.0.22. BLOOD_OBJ_CACHE does.
export BLOOD_DB="$temp/store" XDG_CACHE_HOME="$temp/cache" XDG_STATE_HOME="$temp/state"
export BLOOD_OBJ_CACHE="$temp/cache/objs" BLOOD_PKG_CACHE="$temp/pkgs" BLOOD_CC=${BLOOD_CC:-clang-18}
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
# `bevm_pure` takes `bevm` from the same repository, and Blood refuses that for the clone's file:// address without this.
export BLOOD_PKG_ALLOW_LOCAL=1

tag=v$(sed -n 's/^ *version: "\(.*\)"$/\1/p' core/bevm/package.blood)
git clone --quiet . "$temp/bevm"
git -C "$temp/bevm" update-ref "refs/tags/$tag" HEAD
cp -r "$temp/bevm/examples/embed" "$temp/app"
cd "$temp/app"
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path core/bevm
"$bin/blood" lint
got=$("$bin/blood" run)
[[ $got == $'Bob received 1 ETH\nGas used: 21000' ]] || { echo "Unexpected output: $got" >&2; exit 1; }

# The same for the transaction decoder and the trie. A project needs no grants for any of these packages.
for package in eth_tx eth_trie; do "$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path "core/$package"; done

# The same for the optional backend, as core/bevm_pure/README.md says.
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path core/bevm_pure
cat > embed_tests.blood <<'X'
namespace embed

test "the pure backend answers" {
    let answer = provide { bevm_pure.Pure } { bevm.NativeBackend.answer(4, 18, "abc") }
    assert answer == .Some(.Done { gas_used: 18, output: ['a', 'b', 'c'] })
}

test "the decoder answers" {
    let name = try {
        let _ = eth_tx.decode([])?
        "decoded"
    } catch {
        eth_tx.Invalid { name } => name
        eth_tx.Unsupported { reason } => reason
    }
    assert name == "RLP_ERROR_EOF"
}

test "the trie answers" {
    assert std.enc.hex_32(eth_trie.root([])?) == "56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
}
X
"$bin/blood" test
echo "ok: bevm $tag, eth_tx, eth_trie and bevm_pure install and run outside the workspace"
