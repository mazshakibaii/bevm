#!/usr/bin/env bash
# Check the message of every commit since BASE, except real merges, which commitlint can't skip by itself.
#   bash tools/ci/commits.sh BASE
set -euo pipefail
commits=$(git rev-list --no-merges "$1..HEAD") # on its own line so a bad BASE stops here
failed=0
for commit in $commits; do
  git log -1 --format=%B "$commit" | bunx --bun commitlint || { echo "in commit ${commit:0:7}" >&2; failed=1; }
done
exit "$failed"
