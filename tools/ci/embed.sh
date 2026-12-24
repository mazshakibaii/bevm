#!/usr/bin/env bash
# Install the committed `bevm` into a copy of examples/embed, as an outside project would, and compare what it prints.
# It clones HEAD and gives only that clone the release tag, so it needs neither the published tag nor GitHub.
# Usage: bash tools/ci/embed.sh. Needs Clang 16+. The compiler's installer downloads the pinned release.
set -euo pipefail
cd "$(dirname "$0")/../.."
[[ -z $(git status --porcelain core/bevm examples/embed) ]] || { echo 'Commit core/bevm and examples/embed first. This checks HEAD' >&2; exit 2; }
bin=$(bash tools/blood/install.sh)
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/cache" "$temp/state"
# XDG_CACHE_HOME does not move native objects in 0.0.22. BLOOD_OBJ_CACHE does.
export BLOOD_DB="$temp/store" XDG_CACHE_HOME="$temp/cache" XDG_STATE_HOME="$temp/state"
export BLOOD_OBJ_CACHE="$temp/cache/objs" BLOOD_PKG_CACHE="$temp/pkgs" BLOOD_CC=${BLOOD_CC:-clang-18}
export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off BLOOD_NO_VERDICT_CACHE=1
# Without it, a package that `bevm` takes from this repository is refused, because the clone has a file:// address.
export BLOOD_PKG_ALLOW_LOCAL=1

tag=v$(sed -n 's/^ *version: "\(.*\)"$/\1/p' core/bevm/package.blood)
git clone --quiet . "$temp/bevm"
git -C "$temp/bevm" update-ref "refs/tags/$tag" HEAD
cp -r "$temp/bevm/examples/embed" "$temp/app"
cd "$temp/app"
"$bin/blood" pkg add "file://$temp/bevm" --tag "$tag" --path core/bevm --caps Env,Stdio
"$bin/blood" lint
got=$("$bin/blood" run)
[[ $got == $'Bob received 1 ETH\nGas used: 21000' ]] || { echo "Unexpected output: $got" >&2; exit 1; }
echo "ok: bevm $tag installs and runs outside the workspace"
