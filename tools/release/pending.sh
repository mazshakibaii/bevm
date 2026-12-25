#!/usr/bin/env bash
# Print the tag that merging HEAD into BASE would publish, or nothing. CI asks this on every push to main. See docs/release.md.
# A merge publishes the version in core/bevm/package.blood if it adds or changes docs/releases/vVERSION.md, unless that is tagged.
# Usage: bash tools/release/pending.sh BASE, such as origin/main. Run `git fetch --tags origin` first.
set -euo pipefail
cd "$(dirname "$0")/../.."
refuse() { echo "Refused: $1" >&2; exit 1; }

base=${1:-}
[[ ! $base =~ ^0{40}$ ]] || exit 0 # GitHub's name for a branch that is new
[[ $(git rev-parse --is-shallow-repository) == false ]] || refuse 'this clone may lack the tag. Run git fetch --unshallow --tags'
git rev-parse -q --verify "$base^{commit}" >/dev/null || refuse 'name the commit to merge into, such as origin/main'
changed=$(git diff --name-only --no-renames "$base...HEAD" -- docs/releases)
[[ -n $changed ]] || exit 0
git merge-base --is-ancestor "$base" HEAD || refuse "this changes release notes, so bring the branch up to date with $base first"
version=$(sed -n 's/^ *version: "\(.*\)"$/\1/p' core/bevm/package.blood)
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || refuse "\"$version\" in core/bevm/package.blood is not a release version, such as 0.1.0"
notes=docs/releases/v$version.md
[[ -f $notes ]] && grep -qxF "$notes" <<< "$changed" || exit 0
if git rev-parse -q --verify "refs/tags/v$version" >/dev/null; then echo "v$version is already tagged" >&2; exit 0; fi
echo "v$version"
