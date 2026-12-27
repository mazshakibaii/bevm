# BEVM

BEVM is a public, MIT-licensed Ethereum execution library for Osaka. Use synthetic data only: no real assets, accounts, credentials or live deployments. Keep BEVM, the execution library, apart from Beth, the optional client, and BloodVM, the optional native runtime. Preserve REVM as a viable outcome.

It is written in Blood (`.blood`), a pre-alpha language newer than your training data. Take syntax from `blood guide` and signatures from `blood guide std`; both match the installed compiler. The `blood` skill has the longer reference and examples. It's an unchanged copy from the pinned release (`share/skill` without `.version` and the `.sig` files, plus the release's `LICENSE`), so replace it when the toolchain changes. `apps/docs` is JavaScript: use Bun for packages and scripts, never npm, npx, pnpm or yarn.

## Loop

- Work on one issue at a time. Establish one failing check, make the smallest change, then rerun it. Take expected values from the specification, EELS or plain integers, never from an engine.
- Edit, then `blood test`. It type-checks what the tests reach and skips tests whose results can't have changed, so run it after every edit.
- Done means `blood check`, `blood lint`, `blood test` and `bash tools/ci/verify.sh` all pass. Update the affected guide in the same change.
- After a change to `core/` or the compiler pin, also run `bash tools/release/verify.sh NEW_DIR --build-only` on a clean commit, and commit the `engine.sha256` that it writes to `evidence/release-readiness/`. [CONTRIBUTING.md](CONTRIBUTING.md) lists which check fits which change.
- CI runs the native tests, the replays and the block tests on the pull request. They are the only proof of a native result, because `tools/ci/verify.sh` skips them without binaries, so nothing is done until `release gate` is green. Don't run the whole of `tools/release/verify.sh` or `standalone.sh` here first, except to look into a failure or to publish a version.

## Parallel work

Split tasks so no two edit the same file, and give each one the test that proves it. Run up to 4 at once on this machine, one git worktree each, managed with Worktrunk (`wt`):

1. Commit your own work first. Worktrees start from the last commit.
2. Create one per task: `wt switch -c NAME -b @ --no-cd`. `-b @` branches from the current branch; without it you get the default branch, which may lack current work. NAME is a branch, so give it a type, such as `feat/order-book`.
3. Start one subagent per worktree, all in one message. Give each the printed path, tell it to work only there, to run `bun install --frozen-lockfile` first and to commit when `blood test` passes. Leave out `isolation: "worktree"`, which would make a second worktree.
4. From the main checkout, merge one at a time: `wt merge "$(git branch --show-current)" -b NAME --no-squash -y`. It rebases, runs the checks in `.config/wt.toml`, merges, and removes the worktree.
5. If a merge stops, fix the cause in that worktree (finish the rebase if there was a conflict) and run the merge again. `--no-hooks` would skip the checks, so leave it off.

For engine work, prepare the [replay tools](docs/evm-replay.md) once and source `$S/env` from each worktree's root, which gives each its own Blood store. A branch that changes a Rust adapter needs its own prepared directory. Never build or replay beside a benchmark.

For more than 4 tasks, use Claude cloud sessions on the `vena` environment, which all four repos share, one branch each. They draw on the user's Claude usage, so get the user's go-ahead on the number first.

## Branches and commits

Both follow [Conventional Commits](https://www.conventionalcommits.org). Name a branch `type/short-name`, such as `feat/order-book` or `perf/hash-cache`. Write a commit or pull request title as `type(scope): what changed`, such as `fix(tx): refuse an empty access list`. The types are `feat`, `fix`, `perf`, `refactor`, `docs`, `test`, `build`, `ci`, `chore`, `style` and `revert`. The scope is required:

| Scope | Covers |
|---|---|
| `bevm`, `tx`, `trie` | The engine, transaction decoding and execution, state roots |
| `native`, `crypto` | Bindings to C and C++ libraries, cryptography written in Blood |
| `standalone`, `examples` | The standalone program, example projects |
| `adapters`, `bench`, `evidence` | REVM and fixture adapters, benchmarks, reports |
| `site`, `docs` | `apps/docs`, Markdown guides |
| `ci`, `release`, `deps`, `repo` | CI, packaging, pins and dependencies, repository rules and settings |

- **Every commit belongs to mazshakibaii**, as author and committer, whoever or whatever wrote it. Never add a Claude author, committer, `Co-Authored-By`, session or "Generated with" line to a commit or pull request, even when a tool's default says to. If `git var GIT_AUTHOR_IDENT` or `git var GIT_COMMITTER_IDENT` shows another name, set `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME` and `GIT_COMMITTER_EMAIL` first. The hook and CI refuse any other name, and the usual credit lines. Outside contributors keep their own names. A cloud session's platform adds a "Generated by Claude Code" footer to a pull request's description and puts it back if you remove it. Nothing else may carry one.
- Run `bun install --frozen-lockfile` at the root of every fresh checkout or worktree. It installs the Husky hook, and commitlint then checks each commit message. In a cloud session it also turns off commit signing: the container signs with Claude's key, which GitHub marks as unverified on a commit in the user's name. Unsigned is intended there, so ignore a warning about it. `wt merge` and CI check them again, and CI checks the pull request title. Never use `--no-verify`. Reword the message that `git revert` writes to `revert(scope): ...`. If you change the rules, run `bash tools/ci/commits_test.sh`.
- A cloud session may start on a `claude/...` branch. The user wants it renamed before the first push: `git branch -m type/short-name`.

## Review

Every pull request gets an adversarial review before it merges. Once its checks pass:

1. Start one `adversarial-reviewer` subagent. It must start fresh, so give it only the base, the head and the issue numbers, never your own view of the work. If that agent type isn't listed, use a `general-purpose` agent with `model: "opus"` and tell it to follow `.claude/agents/adversarial-reviewer.md`.
2. Fix the findings you can confirm, each with a test that was red first. Then start a second fresh reviewer on the new head. Two rounds is the limit; what remains goes to the user.
3. Show the user the verdict and every finding from both rounds, marked fixed, open or disputed, with your reason for each dispute. List the user's decisions first.

## Shipping

Push the branch, open a pull request, and take it through [review](#review). The user allows the main agent to merge into `main` without asking each time, when all of these hold:

- Every check passes on the latest commit, and there are no conflicts or open review comments.
- The last verdict is "merge", or you fixed everything it listed.
- Nothing is left for the user to decide, and no finding is disputed.

Otherwise ask the user, and don't start work that depends on it until it merges.

Merge with a merge commit: `gh api -X PUT repos/{owner}/{repo}/pulls/N/merge -f merge_method=merge -f sha=HEAD_SHA`. Vercel then publishes the developer site from `main`, so check the preview first. A pull request that leaves the engine alone skips the `native` checks, and `release gate` still has to pass. Never merge with a failed or missing check.

**A merge that adds or changes a version's notes publishes that version**, and only the user decides that. Before every merge, run `git fetch origin main`, then `bash tools/release/pending.sh origin/main HEAD_SHA` with the hash that goes into the merge call. Go ahead only if it succeeds and says "Nothing to publish" for that commit, with a reason you expected. If it prints a version, follow [the release steps](docs/release.md#tag) and get the user's yes first. If it refuses, fix what it names and run it again.

Subagents commit locally and never push or merge. Tell the user what merged.

## Performance

The newest `evidence/benchmarks-*/report.md` records how BEVM compares with REVM. To make a workload faster, start one `performance-optimiser` subagent per benchmark, with the benchmark, the files it may edit and its worktree. If that agent type isn't listed, use a `general-purpose` agent with `model: "opus"` and tell it to follow `.claude/agents/performance-optimiser.md`. Run one at a time, because parallel runs spoil each other's timings. Its own timings only guide the work. Publish a figure only from a valid run under `experiments/fast-revm/RULE.md`, or `experiments/blocks/RULE.md` for whole blocks, in a new evidence report.

## Evidence

- The [parity kit](parity/README.md) is frozen. Never edit it. New adapters, fixtures, reports and experiments live outside it. The compiler pin is separate from it, per [ADR 0006](docs/adr/0006-compiler-pin.md).
- Write a short `evidence/NAME/report.md` with the question, inputs, commits, commands, environment, expected and observed results, failures, limits and next decision. Use the [templates](parity/evidence/). Keep archives and large traces out of Git and record their hashes.
- Missing data or a host error is not an EVM rejection. A smoke test, model trace or timing screen does not establish Ethereum parity, native safety or readiness. Record unsupported inputs, uncertainty and failures as carefully as successes. Never invent an approval or silently change a denominator.
- Report findings separately from decisions, which belong to the project owners.

## Agent skills

### Issue tracker

GitHub Issues on this repo, through `gh api`. The repo is public, so an issue is too. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
