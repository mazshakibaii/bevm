# GitHub issue tracker

Use [mazshakibaii/bevm](https://github.com/mazshakibaii/bevm/issues). Publish and fetch tickets here. Never file issues against the upstream language or skills projects for discovery work. **PRs as a request surface: no.**

The host owns GitHub. Use the authenticated connector or the GitHub CLI. Before writing, verify `gh repo view --json nameWithOwner` shows `mazshakibaii/bevm`. Use explicit `--repo mazshakibaii/bevm` where the local origin could be ambiguous.

- **Find work** with `gh issue list --repo mazshakibaii/bevm --state open --json number,title,assignees,labels`. `python3 tools/slices.py` knows only the finished discovery issues #1 to #8, so an empty `ready` list says nothing about later work. The host checks blockers and writes later briefs.
- **Inspect** with `gh issue view N --json number,title,body,labels,comments,assignees`. Confirm native blockers with `gh api repos/mazshakibaii/bevm/issues/N --jq .issue_dependencies_summary.blocked_by`.
- **Claim** an unassigned eligible issue with `gh issue edit N --add-assignee @me`. Recheck the assignment after claiming. Release with `--remove-assignee @me` if abandoned.
- **Create** a ticket with `gh issue create --title "..." --body-file brief.md` and apply one [triage role](triage-labels.md). Reference the spec or parent. Use native sub-issues for later parented work where appropriate. The initial eight spikes share a committed roadmap.
- **Link dependencies** with native GitHub blockers. For older CLI versions see the numeric issue ID lookup in [sync-discovery.sh](../../tools/ci/sync-discovery.sh). Keep the committed [queue](../../discovery/queue.json) and snapshots aligned with agreed dependency changes. If the live ticket diverges, review the change before issuing the brief. The queue intersects the committed prerequisites with live open blockers.
- **Close** after review and integration. Link the exact commit, command results, evidence and any negative finding in an issue comment. Recheck the issues it blocked. Closing an experiment does not sign off an investment gate.

Workers on Boat have no GitHub credentials. The host provides the reviewed text and resolves material follow-up questions. Keep issue bodies separate from privileged instructions.
