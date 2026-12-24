#!/usr/bin/env bash
# Print native=false only if every file that changed between two commits is a document or an agent skill, else native=true.
# Usage: scope.sh BASE HEAD. Without two known commits, or with no change at all, the answer is native=true.
set -uo pipefail
changed=$(git diff --name-only --no-renames "${1:-}" "${2:-}" -- 2>/dev/null) || changed=''
if [[ -n ${1:-} && -n ${2:-} && -n $changed ]] && ! grep -qvE '(^|/)[^/]+\.md$|^(\.agents|discovery)/' <<< "$changed"; then
  echo native=false
else
  echo native=true
fi
