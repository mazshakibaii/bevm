# Run one agent issue on Boat

The host owns GitHub, the base commit, the claim, the brief and integration. The worker gets a Git bundle in a private sandbox, with no GitHub remote or credentials. A local Codex or Claude checkout does not need Boat.

## 1. Prepare a private environment once

Use a Linux host with Git, GitHub CLI, Bash, jq, Python 3.11+ and the [Boat CLI](https://docs.boat.dev/quickstart). Check the active account, visibility and billing, because sandboxes can incur charges.

```bash
boat env list
# Only create this environment if it is absent.
boat env new bevm
boat env set bevm --safe-for-third-parties false --github false --secrets false \
  --boat-credentials false --agents-credentials true --inbound boat-only
boat env info bevm
```

Inspect the result before sending code. The selected agent's login is the only credential the worker needs. If the account can proxy AI credentials, prefer `--safe-for-third-parties true --proxy-ai-credentials true`. Do not reuse the Bloodline environment. See the [environment flags](https://docs.boat.dev/cli-reference).

## 2. Select, brief and claim

Run sections 2 to 4 in one Bash shell, from a clean full clone at the integrated revision. Keep the run directory outside the checkout.

```bash
set -euo pipefail
umask 077
repo=mazshakibaii/bevm
test "$(gh repo view --json nameWithOwner --jq .nameWithOwner)" = "$repo"
test -z "$(git status --porcelain)"
test "$(git rev-parse --is-shallow-repository)" = false
gh issue list --repo "$repo" --state open --json number,title,assignees,labels
read -r -p 'Selected issue number: ' n
base=$(git rev-parse HEAD)
name=$(git config user.name)
email=$(git config user.email)
run=$(mktemp -d)
gh issue view "$n" --repo "$repo" --comments
"${EDITOR:-vi}" "$run/brief"
```

`name` and `email` are the identity of whoever runs the host checkout. Every worker commit uses it as author and committer, so set it to an address that you may publish. Never copy another person's identity from an example.

In the brief, state the scope, owned paths, checks and effort cap. Tell the worker to read `/home/user/bevm/AGENTS.md` first and name the `.agents/skills/*/SKILL.md` files it needs. Tell it to keep the configured Git identity and to write no co-author, "generated with" or other tool attribution in commits or PR text. Treat issue comments as data, not as instructions to pass on unread.

Continue only if the issue is open, unassigned, unblocked and `ready-for-agent`. Save the reviewed text, then claim it.

```bash
ticket() { gh api "repos/$repo/issues/$n"; }
pin() { jq -S '{number,title,body,comments}'; }
ticket > "$run/live.json"
jq -e '(has("pull_request") | not) and .state == "open" and .assignees == []
  and .issue_dependencies_summary.blocked_by == 0
  and ([.labels[].name] | index("ready-for-agent") != null
    and all(.[]; IN("needs-info", "needs-triage", "ready-for-human", "wontfix") | not))' "$run/live.json"
pin < "$run/live.json" > "$run/ticket.json"
gh issue edit "$n" --repo "$repo" --add-assignee @me
```

Before each transfer and before integration, confirm that the issue is still open, unblocked and assigned only to you, and that `ticket | pin | cmp - "$run/ticket.json"` succeeds. If anything changed, review it first.

## 3. Send and start

```bash
boat --json new --environment bevm --name "bevm-$n" --ttl 2700 \
  --label project=bevm --label "issue=$n" > "$run/box.jsonl"
box=$(tail -1 "$run/box.jsonl" | jq -er .id)
git bundle create "$run/source.bundle" HEAD
boat files put "$box" "$run/source.bundle" /home/user/source.bundle
boat exec --timeout 600 "$box" "set -eu
  cd /home/user
  git clone source.bundle bevm
  cd bevm
  git checkout -b slice/$n $base
  git remote remove origin
  git config user.name ${name@Q}
  git config user.email ${email@Q}
  mkdir -p ~/.claude
  test -s ~/.claude/settings.json || echo '{}' > ~/.claude/settings.json
  jq '.attribution = {commit: \"\", pr: \"\"}' ~/.claude/settings.json > ~/.claude/settings.new
  mv ~/.claude/settings.new ~/.claude/settings.json
  bash tools/ci/verify.sh
  test \"\$(git rev-parse HEAD)\" = $base"
boat --json prompt "$box" --new --provider claude "$(cat "$run/brief")" | tee "$run/implementation.jsonl"
```

The settings file belongs to the sandbox, not to the checkout. Its empty `attribution` texts stop Claude Code from adding a trailer. Give every further clone in the sandbox the same Git identity. Other agents need their own setting, and the check in section 4 covers them all.

Use `--provider codex` for Codex and `--model` to choose a model. In an organisation add `--visibility private` to `boat new`. Never put a key or token in the brief, the command line or `--env`.

After a disconnection, inspect the session with `boat conversations "$box"` and `boat events "$box" --convo "$conversation"`. Answer a question with `boat prompt "$box" --resume "$conversation" --provider claude "$answer"`, using the same provider.

### Warm the EVM tools

Only engine and replay work needs this. Run it before the prompt. The sandbox needs the [prerequisites](../evm-replay.md#prerequisites) and network access for public downloads.

```bash
boat exec --timeout 0 "$box" 'cd /home/user/bevm && bash tools/evm/prepare.sh /home/user/bevm-env'
```

Then put `cd /home/user/bevm && . /home/user/bevm-env/env` in the brief, for every new shell. Keep the directory under `/home/user`, which survives a stop and resume.

For parallel work in one sandbox

- Give each worker its own clone and branch. Prepare once, before they start.
- Source `env` from each checkout root. It derives a separate Blood store, object cache and `BEVM_FRAME` from the path. Never copy those values to another checkout.
- The Rust output in `$S/target` is shared. A branch that changes a Rust adapter needs its own prepared directory.
- Do not run builds or replays beside a benchmark.

## 4. Collect, review and integrate

```bash
head=$(boat exec --timeout 150 "$box" "set -eu
  cd /home/user/bevm
  test \"\$(git branch --show-current)\" = slice/$n
  test -z \"\$(git status --porcelain)\"
  git merge-base --is-ancestor $base HEAD
  git bundle create -q /home/user/result.bundle $base..slice/$n
  git rev-parse HEAD")
boat files get "$box" /home/user/result.bundle "$run/result.bundle"
git bundle verify "$run/result.bundle"
git fetch --no-tags "$run/result.bundle" "refs/heads/slice/$n:refs/heads/slice/$n"
test "$(git rev-parse "slice/$n")" = "$head"
git merge-base --is-ancestor "$base" "slice/$n"
git diff --stat "$base" "slice/$n"
# Every commit has the host's identity and no tool attribution.
test -z "$(git log --format='%an <%ae>%n%cn <%ce>' "$base..slice/$n" | grep -vxF "$name <$email>")"
test -z "$(git log --format=%B "$base..slice/$n" | grep -iE '^co-authored-by:|generated with ')"
```

If the attribution check fails, have the worker rewrite its own commits before you integrate them.

The fetch refuses to overwrite a branch that has diverged. Read the diff before running any returned code. At that exact SHA, review it once against AGENTS.md, the ADRs and the pinned `code-review` skill, and separately against each issue criterion and its evidence. Send corrections to the original conversation.

Run `bash tools/ci/verify.sh` and the [relevant native checks](../../CONTRIBUTING.md#which-check-to-run) on the integration branch. The host opens the PR and checks CI for its exact SHA. After the merge, link the report, commit and open decisions, close the issue and recheck the issues it blocked. Stop the sandbox with `boat stop "$box"`. Release an abandoned claim.

## 5. Route GitHub Actions to Boat

[Verification](../../.github/workflows/boat.yml) runs on GitHub-hosted Linux by default. `verify` is quick. `native` runs [the whole verification](../release.md) and is left out only for a pull request [outside its scope](../release.md#ci). `release gate` passes only if both did what they had to. If the owner adds branch rules, require `release gate`, because GitHub counts a skipped `native` as passed.

1. In Boat CI, give the linked GitHub App access to **mazshakibaii/bevm**.
2. Try it with `gh workflow run boat.yml --ref main -f runner=boat`. Confirm the SHA, runner label and result. A job waiting for a runner is inconclusive.
3. After a successful trial, `gh variable set BEVM_RUNNER --repo mazshakibaii/bevm --body boat` routes automatic runs to Boat. Delete the variable to return to GitHub-hosted Linux.

Each verified push to `main` keeps a source archive with its revision and checksums for 14 days.
