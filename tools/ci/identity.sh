#!/usr/bin/env bash
# Every commit belongs to the owner. Reads "name <email>" lines and refuses anyone else.
# The owner's address is the GitHub one, or one that already made commits on main.
# GitHub is the committer of merges and edits that the owner makes on github.com.
set -euo pipefail
known=$(git log --format='%an <%ae>' origin/main 2>/dev/null | grep -E '^(Maz|mazshakibaii) <mazshakibaii@' | sort -u || true)
seen=0
while read -r line; do
  seen=1
  person=${line#committer }
  person=${person%>*}\> # without the time that `git var` adds
  [[ $line != 'committer GitHub <noreply@github.com>' ]] || continue
  [[ ! $person =~ ^(Maz|mazshakibaii)\ \<(16126325\+)?mazshakibaii@users\.noreply\.github\.com\>$ ]] || continue
  ! grep -qxF -- "$person" <<<"$known" || continue
  echo "Refused: author and committer must be mazshakibaii, not: $person. See AGENTS.md." >&2
  exit 1
done
((seen)) || { echo 'Refused: nobody was named.' >&2; exit 1; }
