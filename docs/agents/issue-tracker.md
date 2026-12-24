# GitHub issue tracker

Use [mazshakibaii/bevm](https://github.com/mazshakibaii/bevm/issues) for every ticket. Never file BEVM work against the upstream language or skills projects. **PRs as a request surface: no.**

The host owns GitHub. Before writing, check that `gh repo view --json nameWithOwner` shows `mazshakibaii/bevm`. Add `--repo mazshakibaii/bevm` where the local origin could be ambiguous.

- **Find work** with `gh issue list --repo mazshakibaii/bevm --state open --json number,title,assignees,labels`.
- **Inspect** with `gh issue view N --json number,title,body,labels,comments,assignees`. Confirm native blockers with `gh api repos/mazshakibaii/bevm/issues/N --jq .issue_dependencies_summary.blocked_by`.
- **Claim** an unassigned eligible issue with `gh issue edit N --add-assignee @me`. Recheck the assignment after claiming. Release with `--remove-assignee @me` if abandoned.
- **Create** a ticket with `gh issue create --title "..." --body-file brief.md` and apply one [triage role](triage-labels.md). Reference the spec or parent.
- **Link dependencies** with native GitHub blockers. `gh api repos/mazshakibaii/bevm/issues/PARENT --jq .id` gives the numeric ID for `gh api -X POST repos/mazshakibaii/bevm/issues/CHILD/dependencies/blocked_by -F issue_id=ID`.
- **Work** on one branch per issue, `slice/N`, from the integrated revision.
- **Close** after review and integration. Link the exact commit, command results, evidence and any negative finding in an issue comment. Recheck the issues it blocked. Closing an experiment does not sign off an investment gate.

Workers on Boat have no GitHub credentials. The host gives them the reviewed text and answers their questions. The [Boat runbook](boat.md) has the steps.
