#!/usr/bin/env bash
# Print the tag that merging HEAD into BASE would publish, or nothing. CI asks this on every push to main. See docs/release.md.
# A merge publishes the version in core/bevm/package.blood if it adds or changes docs/releases/vVERSION.md, unless GitHub has its tag.
# Usage: bash tools/release/pending.sh BASE, such as origin/main. It reads commits only, never
# uncommitted files, and fails if it can't tell.
set -euo pipefail
cd "$(dirname "$0")/../.."
refuse() { echo "Refused: $1" >&2; exit 1; }

base=${1:-}
[[ ! $base =~ ^0{40}$ ]] || exit 0 # GitHub's name for a branch that is new
git rev-parse -q --verify "$base^{commit}" >/dev/null || refuse 'name the commit to merge into, such as origin/main'
changed=$(git diff --name-only --no-renames "$base...HEAD" -- docs/releases)
[[ -n $changed ]] || exit 0
git merge-base --is-ancestor "$base" HEAD || refuse "this changes release notes, so bring the branch up to date with $base first"
version=$(git show HEAD:core/bevm/package.blood | sed -n 's/^ *version: "\(.*\)"$/\1/p')
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || refuse "\"$version\" in core/bevm/package.blood is not a release version, such as 0.1.0"
notes=docs/releases/v$version.md
if ! git cat-file -e "HEAD:$notes" 2>/dev/null || ! grep -qxF "$notes" <<< "$changed"; then
  echo "Nothing to publish: this changes release notes, but not those of v$version, the version in core/bevm/package.blood" >&2
  exit 0
fi
# Ask GitHub, because a tag in this clone may never have been published.
published=$(git ls-remote origin "refs/tags/v$version") || refuse 'GitHub did not say which tags it has'
if [[ -n $published ]]; then echo "Nothing to publish: v$version is already published" >&2; else echo "v$version"; fi
