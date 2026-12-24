# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use `gh api` for all operations: `gh issue` and `gh pr` are blocked in Claude cloud sessions. `gh` fills in `{owner}/{repo}` when run inside the clone, so type it literally.

## Conventions

- **Create an issue**: write the body to a file, then `gh api repos/{owner}/{repo}/issues -f title="..." -F body=@FILE -f 'labels[]=needs-triage' --jq '{number, id, html_url}'`.
- **Read an issue**: `gh api repos/{owner}/{repo}/issues/<n>` and `gh api 'repos/{owner}/{repo}/issues/<n>/comments?per_page=100'`.
- **List issues**: `gh api 'repos/{owner}/{repo}/issues?state=open&per_page=100&page=1' --jq '[.[] | select(.pull_request | not) | {number, title, body, labels: [.labels[].name]}]'`. Add `&labels=NAME` to filter, and raise `page` until a page comes back empty.
- **Make an issue a sub-issue of a parent**: `gh api repos/{owner}/{repo}/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>` (the database `id`, not the `#number`). Without sub-issues, put `Part of #<parent>` at the top of the child body.
- **Comment on an issue**: `gh api repos/{owner}/{repo}/issues/<n>/comments -F body=@FILE`
- **Apply a label**: `gh api repos/{owner}/{repo}/issues/<n>/labels -f 'labels[]=NAME'`
- **Remove a label**: `gh api -X DELETE repos/{owner}/{repo}/issues/<n>/labels/NAME`
- **Close**: comment, then `gh api -X PATCH repos/{owner}/{repo}/issues/<n> -f state=closed`

## Pull requests as a triage surface

**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_

When set to `yes`, PRs run through the same labels and states as issues. Comments, labels and closing use the issue commands above, with the PR's number.

- **Read a PR**: `gh api repos/{owner}/{repo}/pulls/<n>`, and add `-H 'Accept: application/vnd.github.diff'` for the diff.
- **List external PRs for triage**: `gh api 'repos/{owner}/{repo}/pulls?state=open&per_page=100' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.

GitHub shares one number space across issues and PRs. `issues/<n>` answers for both; a PR has a `pull_request` field.

## When a skill says "publish to the issue tracker"

Create a GitHub issue.

## When a skill says "fetch the relevant ticket"

Read it as in **Read an issue** above.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a single issue with **child** issues as tickets.

- **Map**: a single issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body.
- **Child ticket**: an issue linked to the map as a sub-issue (see above). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.
- **Blocking**: GitHub's native issue dependencies. Add an edge with `gh api repos/{owner}/{repo}/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`. GitHub reports `issue_dependencies_summary.blocked_by` (open blockers only, the live gate). Where dependencies aren't available, put `Blocked by: #<n>, #<n>` at the top of the child body. A ticket is unblocked when every blocker is closed.
- **Frontier query**: list the map's open children (`gh api 'repos/{owner}/{repo}/issues/<map>/sub_issues?per_page=100'`), drop any with an open blocker or an assignee; first in map order wins.
- **Claim**: `gh api repos/{owner}/{repo}/issues/<n>/assignees -f "assignees[]=$(gh api user --jq .login)"`, the session's first write.
- **Resolve**: comment the answer, close the issue, then append a context pointer (gist + link) to the map's Decisions-so-far.
