# BEVM

This repository holds an Osaka execution prototype. No investment or release gate has passed. Use synthetic data, no real assets, accounts, credentials or live deployments. Separate BEVM, the Ethereum execution library, from Beth, the optional client, and BloodVM, the optional native runtime. Preserve REVM as a viable outcome.

## Start here

1. Read the assigned GitHub issue and the [current status](evidence/sprint/report.md). The [discovery experiments](discovery/README.md) S01 to S08 are finished. Later scope and results are in the [release notes](RELEASE_NOTES.md), [release guide](docs/release.md) and [comparison report](evidence/comparison/report.md). If no issue is given, ask the host. A label alone does not clear a blocker.
2. Read the relevant part of the [handover](parity/BEVM-Handover.md), [glossary](GLOSSARY.md) and applicable [ADRs](docs/adr/). Read prerequisite reports and identify which claim this issue can test.
3. Work on one issue in `slice/<GitHub number>`. Respect its path ownership and total effort cap. Commit only intended paths. A Boat worker uses the reviewed host brief and a checkout without a push remote. The host owns live issue state, integration, reviews, credentials and CI.
4. Establish one failing check, make the smallest change, then rerun it. Use independent expected values. Record unsupported inputs, uncertainty and failures just as carefully as successes.

## Agent skills

### Issue tracker

GitHub Issues in `mazshakibaii/bevm` is the source of truth. See [issue-tracker.md](docs/agents/issue-tracker.md). `tools/slices.py` and the [offline snapshots](discovery/) cover only discovery issues #1 to #8. For later work the host uses `gh issue list` and writes the brief. A checkout with no GitHub access uses that brief.

### Triage labels

Use the five canonical Matt Pocock roles in [triage-labels.md](docs/agents/triage-labels.md). Recheck assignment and dependency state before claiming.

### Domain docs

One [glossary](GLOSSARY.md) and one [ADR directory](docs/adr/). See [domain.md](docs/agents/domain.md). Update the affected guide with the behaviour and test in the same change.

### Local skills

The checkout contains the [pinned engineering skills and Blood guide](.agents/skills/). For experiments start with `research` or `prototype`, for implementation use `tdd`, and for review use `code-review`. Read `.agents/skills/blood/SKILL.md` before editing Blood code. Use [provenance](third_party/README.md) for versions. Avoid installing duplicates. Repository boundaries and explicit user instructions control scope.

## Commands and evidence

- `bash tools/ci/verify.sh` checks the immutable kit, pinned skills, discovery queue, Python harnesses and toy model. It needs Python 3.11+ and GNU coreutils. Run it from the repository root.
- `bash tools/release/verify.sh NEW_DIR` is the one command for a native result. It prepares the pinned dependencies, builds the release binaries from a clean commit, sets every path, runs all required tests and the whole Osaka replay, and fails if a required test did not run. Use it after an engine, adapter or tool change. [CONTRIBUTING.md](CONTRIBUTING.md) lists the faster checks for the work before that.
- `bash tools/blood/check.sh` downloads and verifies Blood 0.0.21 on supported Linux machines and runs workspace checks. For binaries add the corresponding native build and tests. Record the exact toolchain. See [build.md](docs/build.md).
- [EVM replay](docs/evm-replay.md) describes the prepared dependencies and the replay of all 14,664 frozen Osaka cases on its own. `tools/ci/verify.sh` skips the native tests without binaries. Source the prepared `env` from each checkout root to keep parallel Blood caches apart.
- The [parity kit](parity/README.md) is frozen. Run its documented commands inside `parity/`. New adapters, fixtures, reports and experiments live outside it. Treat a baseline change as an explicit reviewed revision.
- Store a concise `evidence/Sxx/report.md` with the question, inputs, commits, commands, environment, expected vs observed results, failures, spend, limitations and next decision. Use [templates](parity/evidence/). Keep archives and large traces out of Git. Record durable private locations and hashes.
- Missing data or host errors cannot count as EVM rejections. A smoke test, model trace or timing screen cannot establish Ethereum parity, native safety or deployment readiness. Never fabricate an approval or silently change a denominator.
- Return **READY** with issue, commit, scope, commands and results, evidence and residual risks. For an unresolved dependency return **QUESTION** with the smallest decision needed, impact and recommendation after completing independent work. A failed experiment can be complete evidence. Keep gate approval with its named owner.

See the [Boat runbook](docs/agents/boat.md) for dispatch, collection, review and recovery. No worker should assign issues, alter host settings, publish artifacts or merge on its own.
