#!/usr/bin/env bash
# Every commit belongs to the owner. Reads "name <email>" lines and refuses anyone else.
# GitHub is the committer of merges and edits that the owner makes on github.com.
set -euo pipefail
others=$(grep -vE '^(committer )?(Maz|mazshakibaii) <([0-9]+\+)?mazshakibaii@|^committer GitHub <noreply@github\.com>$' || true)
[[ -z $others ]] || { echo "Refused: author and committer must be mazshakibaii, not: $others. See AGENTS.md." >&2; exit 1; }
