#!/usr/bin/env bash
# Print the tag that merging COMMIT into BASE would publish, or nothing. CI asks this on every push to main. See docs/release.md.
# A merge publishes the version in core/bevm/package.blood if it adds or changes docs/releases/vVERSION.md, unless GitHub has its tag.
# Usage: bash tools/release/pending.sh BASE COMMIT, such as origin/main and the full hash that you will merge. It reads
# commits only, whatever is checked out, says on stderr which one it judged, and fails if it can't tell.
set -euo pipefail
cd "$(dirname "$0")/../.."
refuse() { echo "Refused: $1" >&2; exit 1; }

base=${1:-} commit=${2:-}
# Only the full hash: HEAD or a branch may name something else in this checkout.
[[ $commit =~ ^[0-9a-f]{40}$ ]] && git cat-file -e "$commit^{commit}" 2>/dev/null || refuse 'name the full hash of the commit to merge, and fetch it first'
nothing() { echo "Nothing to publish by merging ${commit:0:7} into $base: $1" >&2; exit 0; }
[[ ! $base =~ ^0{40}$ ]] || nothing 'the branch is new' # GitHub's name for that
git rev-parse -q --verify "$base^{commit}" >/dev/null || refuse 'name the commit to merge into, such as origin/main'
changed=$(git diff --name-only --no-renames "$base...$commit" -- docs/releases)
[[ -n $changed ]] || nothing 'it changes no release notes'
git merge-base --is-ancestor "$base" "$commit" || refuse "this changes release notes, so bring the branch up to date with $base first"
version=$(git show "$commit:core/bevm/package.blood" | sed -n 's/^ *version: "\(.*\)"$/\1/p')
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || refuse "\"$version\" in core/bevm/package.blood is not a release version, such as 0.1.0"
notes=docs/releases/v$version.md
if ! git cat-file -e "$commit:$notes" 2>/dev/null || ! grep -qxF "$notes" <<< "$changed"; then
  nothing "it changes release notes, but not those of v$version, the version in core/bevm/package.blood"
fi
# Ask GitHub, because a tag in this clone may never have been published.
published=$(git ls-remote origin "refs/tags/v$version") || refuse 'GitHub did not say which tags it has'
[[ -z $published ]] || nothing "v$version is already published"
echo "v$version"
