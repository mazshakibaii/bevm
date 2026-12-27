#!/usr/bin/env bash
# Install the committed packages into a copy of examples/embed and of standalone/block_example, as an outside project would, and
# compare what they print.
# It clones HEAD and gives only that clone the release tag, so it needs neither the published tag nor GitHub.
# Usage: bash tools/ci/embed.sh. Needs Clang 16+. The compiler's installer downloads the pinned release.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ -z $(git status --porcelain core standalone examples/embed) ]] || { echo 'Commit core, standalone and examples/embed first. This checks HEAD' >&2; exit 2; }
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/cache" "$temp/state"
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

# Whole blocks, with the linked library for signers. The example's own package file takes them from the workspace.
mkdir "$temp/block"
cp "$temp/bevm/standalone/block_example/example.blood" "$temp/block/"
cd "$temp/block"
export BLOOD_DB="$temp/block-store" # A store belongs to one project.
cat > package.blood <<'X'
Package {
    name: "block_example"
    entry: "block_example.main"
    toolchain: "0.0.24"
    ffi: Ffi { symbols: [] }
}
X
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path core/bevm
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path core/bevm_block
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path standalone/bevm_native --allow-ffi
got=$("$bin/blood" run)
[[ $got == $'Spoiled block: INVALID_STATE_ROOT, and the contract has 0 wei\nBlock 1: valid, 53279 gas, and the contract has 2000000000 wei' ]] ||
  { echo "Unexpected output: $got" >&2; exit 1; }

# A block on demand that nobody accepts or discards must not compile. The same program with `discard` must.
pending() { # LAST_LINE
  cat > pending.blood <<X
namespace block_example

fn pending(raw: [u8], chain: bevm_block.ChainContext, mut s: bevm.State) needs { bevm_block.TxReader, bevm.NativeBackend, bevm.StateSource } fails { bevm_block.BlockInvalid, bevm_block.BlockUnsupported } {
    let block = bevm_block.run_block_on_demand(raw, .None, chain, .Osaka, bevm_block.BlobParams { target: 6, max: 9, fraction: 5007716 }, mut s)?
    $1
}
X
  "$bin/blood" check 2>&1
}
pending 'block.discard(mut s)' > "$temp/kept" || { cat "$temp/kept" >&2; exit 1; }
! pending '' > "$temp/ignored" || { echo 'An ignored PendingBlock compiles' >&2; exit 1; }
grep -q 'linear' "$temp/ignored" || { cat "$temp/ignored" >&2; exit 1; }
echo "ok: bevm $tag, eth_tx, eth_trie, bevm_pure, bevm_block and bevm_native install and run outside the workspace"
