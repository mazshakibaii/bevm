#!/usr/bin/env bash
# Check every commit since BASE: who made it, and its message. Real merges have no message to check.
# FORK=true skips the first check, because a contributor's commits carry their own name.
#   bash tools/ci/commits.sh BASE
set -euo pipefail
commits=$(git rev-list "$1..HEAD") # on its own line so a bad BASE stops here
failed=0
for commit in $commits; do
  bad=0
  [[ ${FORK:-} == true ]] || git log -1 --format='%an <%ae>%ncommitter %cn <%ce>' "$commit" | bash tools/ci/identity.sh || bad=1
  git rev-parse -q --verify "$commit^2" >/dev/null || git log -1 --format=%B "$commit" | bunx --bun commitlint || bad=1
  ((bad == 0)) || { echo "in commit ${commit:0:7}" >&2; failed=1; }
done
exit "$failed"
