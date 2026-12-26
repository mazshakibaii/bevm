#!/usr/bin/env bash
# Print native=false only if a push to main is one merge of a branch that was up to date, adds nothing of its own, publishes no
# version, and passed the release gate on its pull request. Then that run tested exactly these files. In doubt, native=true.
# Usage: merged.sh BEFORE COMMIT, both full hashes. Needs the whole history, GITHUB_REPOSITORY and GH_TOKEN for gh.
set -uo pipefail
cd "$(dirname "$0")/../.."
before=${1:-} commit=${2:-}
tested() {
  local tag gates
  [[ -n $before && $(git rev-parse -q --verify "$commit^1") == "$before" ]] &&
    git merge-base --is-ancestor "$before" "$commit^2" && git diff --quiet "$commit^2" "$commit" -- &&
    tag=$(bash tools/release/pending.sh "$before" "$commit") && [[ -z $tag ]] &&
    gates=$(gh api "repos/$GITHUB_REPOSITORY/commits/$(git rev-parse "$commit^2")/check-runs?check_name=release%20gate&per_page=100" \
      --jq '[.check_runs[] | select(.app.slug == "github-actions") | .conclusion // "none"] | unique | join(" ")') && [[ $gates == success ]]
}
if tested 2> /dev/null; then echo native=false; else echo native=true; fi
