#!/usr/bin/env bash
# Print native=false only if a push to main is one merge of a branch that was up to date, adds nothing of its own, publishes no
# version, and passed the release gate on its pull request, and main had passed it before the merge. Then the native run has
# tested these files, or files that scope.sh finds equal for it. In doubt, native=true.
# Usage: merged.sh BEFORE COMMIT, both full hashes. Needs the whole history, GITHUB_REPOSITORY and GH_TOKEN for gh.
set -uo pipefail
cd "$(dirname "$0")/../.."
before=${1:-} commit=${2:-}
passed() { # COMMIT
  local gates
  gates=$(gh api "repos/$GITHUB_REPOSITORY/commits/$1/check-runs?check_name=release%20gate&per_page=100" \
    --jq '[.check_runs[] | select(.app.slug == "github-actions") | .conclusion // "none"] | unique | join(" ")') && [[ $gates == success ]]
}
tested() {
  local tag branch
  [[ -n $before && $(git rev-parse -q --verify "$commit^1") == "$before" ]] && branch=$(git rev-parse -q --verify "$commit^2") &&
    git merge-base --is-ancestor "$before" "$branch" && git diff --quiet "$branch" "$commit" -- &&
    tag=$(bash tools/release/pending.sh "$before" "$commit") && [[ -z $tag ]] && passed "$branch" && passed "$before"
}
if tested 2> /dev/null; then echo native=false; else echo native=true; fi
