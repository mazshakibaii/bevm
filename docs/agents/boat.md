# Run one agent issue on Boat

The host owns GitHub, the base commit, the work claim, the brief and integration. The sandbox receives a Git bundle with no GitHub remote. Boat AI sessions and GitHub Actions runners are independent. A local Codex or Claude checkout needs neither a Boat environment nor a second skills installation.

## 1. Prepare a private environment once

Use a Linux host with Git, GitHub CLI, Bash, jq, GNU coreutils, Python 3.11+ and the [Boat CLI](https://docs.boat.dev/quickstart). Sign in to the intended account and verify your [Codex or Claude connection](https://docs.boat.dev/integrated-agents/keys). Check the active organisation, visibility and billing scope. Sandboxes can incur charges. Use a dedicated environment with no automatic repository checkout, no setup scripts that fetch private code and no unsupervised secrets.

```bash
boat env list
# Only create this environment if it is absent.
boat env new bevm
boat env set bevm --safe-for-third-parties false --github false --secrets false \
  --boat-credentials false --agents-credentials true --inbound boat-only
boat env info bevm
boat prompt --help
```

Inspect the effective configuration before transferring code. The only credentials the worker needs are for the selected agent. A dedicated credential profile limits exposure. Where the account has AI credential proxying enabled, prefer the safe environment with `--safe-for-third-parties true --proxy-ai-credentials true`. Keep the sandbox private. Do not repurpose the Bloodline environment or pass a host GitHub token to the worker. See the [environment flags](https://docs.boat.dev/cli-reference) and [Codex skill locations](https://docs.boat.dev/integrated-agents/customize).

## 2. Select and review a brief

Start on a clean, integrated revision in a full clone. `tools/slices.py` is read-only and covers only the finished discovery issues #1 to #8. For anything later the host selects with `gh` and writes the brief. Recheck live comments and requirements before claiming work. Keep the run directory outside the checkout.

```bash
set -euo pipefail
umask 077
test "$(gh repo view --json nameWithOwner --jq .nameWithOwner)" = mazshakibaii/bevm
test -z "$(git status --porcelain)"
test "$(git rev-parse --is-shallow-repository)" = false
gh issue list --repo mazshakibaii/bevm --state open --json number,title,assignees,labels
read -r -p 'Selected issue number: ' n
base=$(git rev-parse HEAD)
run=$(mktemp -d)
printf '%s\n' "$base" > "$run/base"
gh issue view "$n" --repo mazshakibaii/bevm --comments
"${EDITOR:-vi}" "$run/brief"   # for #1 to #8: python3 tools/slices.py brief "$n" > "$run/brief"
cat "$run/brief"
```

State the scope, owned paths, checks and effort cap in the brief, and tell the worker to read `/home/user/bevm/AGENTS.md` first. Reconcile differences between the brief and live ticket. Keep instructions reviewed by the host separate from comments. The path `/home/user/bevm` is specific to Boat.

## 3. Dispatch on the host

These transfer commands support only discovery issues #1 to #8. For any other issue follow [Later issues](#later-issues) for the claim and both transfers.

```bash
python3 tools/slices.py ready | grep -E "^#$n "
gh issue edit "$n" --repo mazshakibaii/bevm --add-assignee @me
gh issue view "$n" --repo mazshakibaii/bevm --json assignees,state
# Check the claim and the active Boat account before starting the sandbox.
boat --json new --environment bevm --name "bevm-$n" --ttl 2700 \
  --label project=bevm --label "issue=$n" > "$run/box.jsonl"
box=$(tail -1 "$run/box.jsonl" | jq -er .id)
bash tools/boat-worktree.sh prepare "$box" "$n" "$base"
boat --json prompt "$box" --new --provider codex "$(cat "$run/brief")" \
  | tee "$run/implementation.jsonl"
```

For an organisation sandbox set `--visibility private` on `boat new`. The 2,700 seconds are an initial wall-clock limit. Record cumulative effort across resumptions against the spike's person-day budget. A worker may finish early with useful negative evidence. Keep long logs private. For a persistent host use a supervised service or a terminal multiplexer. If disconnected, use `boat conversations "$box"` and `boat events "$box" --convo "$conversation"` to inspect the original session before resuming. Answer a pending question with `boat prompt "$box" --resume "$conversation" --provider codex "$answer"`.

[Preparation](../../tools/boat-worktree.sh) transfers the committed history reachable from HEAD in small chunks, removes the temporary origin, verifies the kit and links the pinned checkout skills under the fresh worker's `~/.codex/skills`. Existing conflicting installations stop preparation. Use a clean sandbox. The helper makes no Claude skill links, so name the needed `.agents/skills/*/SKILL.md` files in a Claude brief. Read the checkout's `AGENTS.md` even when the provider starts in the home directory.

### Later issues

The transfer helper refuses issues outside the discovery queue. Keep that check. The host transfers by hand, with one reviewed ticket and one commit pinned throughout.

1. **Check and pin.** After section 2, in the same shell, this requires an open, unassigned, unblocked issue in the `ready-for-agent` role, then saves the reviewed text:

   ```bash
   ticket() { gh api "repos/mazshakibaii/bevm/issues/$n"; }
   pin() { jq -S '{number,title,body,comments}'; }
   ticket > "$run/live.json"
   jq -e '(has("pull_request") | not) and .state == "open" and .assignees == []
     and .issue_dependencies_summary.blocked_by == 0
     and ([.labels[].name] | index("ready-for-agent") != null
       and all(.[]; IN("needs-info", "needs-triage", "ready-for-human", "wontfix") | not))' "$run/live.json" &&
     pin < "$run/live.json" > "$run/ticket.json"
   ```

2. **Claim.** Assign the issue as above. Before each transfer, and again before integration, confirm that it is open, unblocked and assigned only to you, that `ticket | pin | cmp - "$run/ticket.json"` succeeds, and that `base` still equals `$run/base`. If anything changed, stop and review it before pinning again.
3. **Send.** With HEAD at `base` and a clean checkout, bundle HEAD and copy the bundle to a new private sandbox with `boat files`, which works with inbound access closed. There, clone it to `/home/user/bevm`, create `slice/<number>` at `base`, remove the origin, set the worker Git identity and run `bash tools/ci/verify.sh`. Confirm that the worker's HEAD equals `base` before prompting.
4. **Collect.** Require a clean worker checkout on that branch, descended from `base`. Record its HEAD, bundle `base..slice/<number>` and copy it back. Run `git bundle verify`, fetch the branch without force, and confirm that it has the recorded HEAD and descends from `base`. Review that exact SHA as in section 4.

### Use Claude

Replace only the prompt command. The agent login comes from the environment's credential setting. Never put a key or token in the brief, the command line or `--env`.

```bash
boat --json prompt "$box" --new --provider claude --model opus-5-6 "$(cat "$run/brief")" \
  | tee "$run/implementation.jsonl"
```

Omit `--model` for the account default. `boat prompt --help` lists current models. Resume with the same provider: `boat prompt "$box" --resume "$conversation" --provider claude "$answer"`.

### Warm the EVM tools

Only engine and replay work needs this. Run it after the transfer and before the prompt. The sandbox needs the [prerequisites](../evm-replay.md#prerequisites) and network access for public downloads, but no credentials.

```bash
boat exec --timeout 0 "$box" 'cd /home/user/bevm && bash tools/evm/prepare.sh /home/user/bevm-env'
```

Then put `cd /home/user/bevm && . /home/user/bevm-env/env` in the brief, for every new shell. Keep the directory under `/home/user`, which survives a stop and resume.

For parallel work in one sandbox:

- Give each worker its own clone and branch. Prepare once, before they start.
- Source `env` from each checkout root. It derives a separate Blood store, object cache and `BEVM_FRAME` from the path. Never copy those values to another checkout.
- The Rust output in `$S/target` is shared. A branch that changes a Rust adapter needs its own prepared directory.
- Do not run builds or replays beside a benchmark.

## 4. Collect, review and integrate

```bash
bash tools/boat-worktree.sh collect "$box" "$n" "$base"
git diff --stat "$base" "slice/$n"
git diff "$base" "slice/$n"
git rev-parse "slice/$n"
```

Collection requires a clean worker checkout and a committed descendant of the recorded base. It imports a local branch and leaves the host checkout unchanged. Review changed paths before running any returned code. Check standards against AGENTS.md, affected ADRs and the pinned code-review guidance. Separately check the specification against each issue criterion, independent oracles, files and replay evidence. Use read-only reviews at the same SHA. Resolve discrepancies with the original conversation. Keep the sandbox and review paths isolated from secrets.

Run `bash tools/ci/verify.sh` and the relevant native checks on a reviewed integration branch. The host submits the PR and checks the CI result for its exact SHA. After integration link the report, final commit and outstanding decisions before closing the issue. Recheck the issues it blocked. Stop idle sandboxes with `boat stop "$box"`. Release abandoned claims. No step here deploys a venue, starts trading or approves a gate.

## 5. Route GitHub Actions to Boat

[Verification](../../.github/workflows/boat.yml) starts on GitHub-hosted Linux. This keeps initial checks available while the private runner is being connected.

The workflow has three jobs. `verify` is quick. `native` builds the release binaries and runs [the whole verification](../release.md) from an empty directory. It is left out only for a pull request [outside its scope](../release.md#ci). `release gate` passes only if both did what they had to. If the owner adds branch rules, `release gate` is the check to require. GitHub counts a skipped `native` as passed.

1. In Boat CI check the linked GitHub account and grant its CI GitHub App access to **mazshakibaii/bevm** if needed. Confirm private repo coverage and billing with the owner.
2. In [Actions](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml), choose **Run workflow**, branch `main` and runner `boat`. Equivalently run `gh workflow run boat.yml --ref main -f runner=boat`. Confirm the exact SHA, runner label and job result. A job waiting for a runner is inconclusive.
3. After a successful trial run `gh variable set BEVM_RUNNER --repo mazshakibaii/bevm --body boat` to route PR, integration and main verification to Boat. Delete this variable to return automatic runs to GitHub-hosted Linux. The manual runner selector remains independent.
4. Main pushes publish a private 14-day source archive with the exact revision and checksums after successful verification. The separate [discovery configuration](../../.github/workflows/discovery.yml) only sets up missing labels and dependencies on trusted main. It has no access to Boat credentials.
