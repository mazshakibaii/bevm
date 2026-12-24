#!/usr/bin/env bash
# Idempotent GitHub provisioning. Only add missing labels and edges for the eight discovery issues.
set -euo pipefail
cd "$(dirname "$0")/../.."
repo=mazshakibaii/bevm
[[ $(gh repo view "$repo" --json nameWithOwner --jq .nameWithOwner) == "$repo" ]]
gh label create needs-triage --repo "$repo" --color d4c5f9 --description 'Awaiting assessment' || gh api "repos/$repo/labels/needs-triage" --silent
gh label create needs-info --repo "$repo" --color fbca04 --description 'Waiting for information' || gh api "repos/$repo/labels/needs-info" --silent
gh label create ready-for-agent --repo "$repo" --color 0e8a16 --description 'Specified for an agent, check open blockers before dispatch' || gh api "repos/$repo/labels/ready-for-agent" --silent
gh label create ready-for-human --repo "$repo" --color 1d76db --description 'Requires a human decision or implementation' || gh api "repos/$repo/labels/ready-for-human" --silent
gh label create wontfix --repo "$repo" --color ffffff --description 'No further work planned' || gh api "repos/$repo/labels/wontfix" --silent

queue=discovery/queue.json
while read -r number spike; do
  title=$(gh api "repos/$repo/issues/$number" --jq .title)
  [[ "$title" == "[$spike] "* ]] || { echo "Unexpected title for #$number" >&2; exit 1; }
done < <(jq -r '.[] | [.number,.spike] | @tsv' "$queue")
while read -r child parent; do
  endpoint="repos/$repo/issues/$child/dependencies/blocked_by"
  existing=$(gh api "$endpoint?per_page=100")
  if jq -e --argjson n "$parent" 'any(.[]; .number == $n)' <<<"$existing" >/dev/null; then continue; fi
  dbid=$(gh api "repos/$repo/issues/$parent" --jq .id)
  gh api -X POST "$endpoint" -F "issue_id=$dbid" --silent
  echo "Linked #$child to prerequisite #$parent"
done < <(jq -r '.[] | .number as $child | .blocked_by[] | [$child,.] | @tsv' "$queue")
