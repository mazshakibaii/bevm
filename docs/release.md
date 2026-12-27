# Verify and package BEVM

BEVM is available as [MIT-licensed source](../LICENSE). To run the example, use the [quickstart](../README.md#get-started). To check a build or create a local Linux x86-64-v3 package, follow the steps below.

## Verify

Start from a clean checkout of the final commit, with the [listed tools](evm-replay.md#prerequisites) installed. The output must be a new directory outside the checkout.

```bash
S=/tmp/bevm-env
bash tools/release/verify.sh ../verified --prepared "$S" --expect evidence/release-readiness/engine.sha256
```

[verify.sh](../tools/release/verify.sh) prepares the pinned dependencies in `$S`, builds the release binaries and runs every required test and the whole Osaka and Amsterdam replay on those files. It writes `summary.json` only if all of it ran and passed. [tests.json](../tools/release/tests.json) lists the Python tests that must run and the few historical ones that may be absent. The logs are in `../verified/logs`.

`--expect` also requires the four Blood binaries to match the [recorded digests](../evidence/release-readiness/engine.sha256). If they differ, the message says whether `core/`, libLLVM or neither changed. After an intended engine change, run with `--build-only` in place of `--expect` on Ubuntu 24.04 x86-64, copy `engine.sha256` from the output to `evidence/release-readiness/` and commit it. That only builds, with the [linker that CI uses](#ci). CI then tests the new commit in full and compares its binaries with the file.

## CI

On GitHub-hosted Ubuntu 24.04, Blood can pick LLVM's LLD in place of GNU ld, and Clang can select newer GCC startup files. Both change the binary hashes. CI adds `--pin-linker` to the verification command above. It selects GNU ld.bfd and [downloads verified GCC 13 files](../tools/release/pin-linker.sh) into the output directory without changing the host. Use that flag to reproduce CI on Ubuntu 24.04 x86-64. It requires network access.

The [workflow](../.github/workflows/boat.yml) runs these jobs side by side:

| Job | What it runs | When |
|---|---|---|
| `verify` | [verify.sh](../tools/ci/verify.sh), [check.sh](../tools/blood/check.sh) and [embed.sh](../tools/ci/embed.sh), each on its own machine | Always, but only the first if nothing but Markdown and `apps/docs` changed |
| `native (engine)` | The verification command above, [sometimes without the two corpora](#what-ci-doesnt-repeat) | When the engine needs it |
| `native (standalone)` | [standalone.sh](../tools/release/standalone.sh), which builds and tests the [standalone program](standalone.md#test). Only this part replays the 13 forks before Osaka, and runs all 83,611 [block tests](../adapters/block/README.md) | With `native (engine)` |
| `release gate` | Passes only if all of the above did, or `native` was not needed. Require this one, because GitHub counts a skipped `native` as passed | Always |
| `release` | Publishes a [version](#tag) | On `main`, after `native` and the gate have passed |

The `scope` job decides whether `native` is needed. In doubt, it is.

- **On a pull request**, [scope.sh](../tools/ci/scope.sh) leaves it out if the only changes are Markdown, `apps/docs`, `examples/embed` and the `version` line of `core/bevm/package.blood`. Other checks cover those.
- **On a later push to the same pull request**, only what changed since the last push that passed counts, if that one had all of `main`. Cancelled and failed pushes in between don't matter.
- **On `main`**, [merged.sh](../tools/ci/merged.sh) leaves it out if the pull request was up to date and passed the gate, and `main` had passed it before the merge. A merge that publishes a version always gets it.
- **A manual run** always gets it.

Runs share the pinned test data through GitHub's cache: the fixtures, the cases taken from them, the library sources and the test vectors. Every script checks them against a digest in this repository before it uses them. Programs are never shared, because each run builds its own. The block tests aren't either: the standalone part makes their 3.5 GB from the kept fixtures, beside its library tests, because both parts would have to unpack them. A pull request can read what its own runs or `main` kept, but not what another one did. So `main` runs `native` whenever nothing is kept. That happens after a change to a pin, or when GitHub drops data that nothing has used for a week.

A pull request into another branch than `main` gets none of these jobs. If you move it to `main`, push again to start them.

Jobs run on GitHub-hosted runners. The Actions variable `BEVM_RUNNER=boat` moves them to Boat. Deleting it moves them back.

The standalone program is not part of the package below, and CI does not compare its digest. CI does compare the [bevm_native](../standalone/bevm_native/README.md#the-archive) archive with what its pinned sources give.

### What CI doesn't repeat

[plan.sh](../tools/ci/plan.sh) looks for a commit that already passed: the last earlier push of the pull request that did, or else `main`. `main` must have passed in both cases. If there is none, everything runs.

`native (engine)` always builds the four Blood binaries. It takes the results of the two full corpora from that commit if it recorded the same binaries and the scripts, data and pins that the [replay](../evidence/sprint/replay.sh) reads are the same too. The other native tests, the sample, the planted faults and the frames still run. The summary then names the commit in `corporaReusedFrom`, and [the packer](#pack) refuses it.

A manual run, and any run of `native` on `main`, tests everything. A merge that publishes a version always gets such a run, so a published version is always tested in full.

## Tag

A tag is what `blood pkg add github:mazshakibaii/bevm@vX.Y.Z --path core/bevm` installs. A published tag must never move, because projects lock its commit.

**A merge into `main` publishes a version if it adds or changes that version's notes.** After the [release gate](#ci) passes, [CI](../.github/workflows/boat.yml) creates the tag and the GitHub release on the merge commit. Nobody pushes a tag by hand. An agent can do every step below, but only the owner decides to publish.

1. **Prepare it.** In a pull request titled `chore(release): vX.Y.Z`, set `version` in [core/bevm/package.blood](../core/bevm/package.blood) and write `docs/releases/vX.Y.Z.md`. Say what changed for someone who uses BEVM, and what it still can't do. Use full web addresses, because relative links break on the release page. Bring [RELEASE_NOTES.md](../RELEASE_NOTES.md) up to date too. It describes BEVM as a whole, and changing it alone publishes nothing.
2. **Check it.** Take it through its checks and review. Then run `git fetch origin main`, and check that this prints `vX.Y.Z`. `HEAD_SHA` is the full hash of the commit to merge:

   ```bash
   bash tools/release/pending.sh origin/main HEAD_SHA
   ```

3. **Ask the owner.** Show them the full notes and any open finding, then ask whether to publish vX.Y.Z. Only their yes to that question counts, for that version and those notes. If either changes, or `main` gains anything before the merge, bring the branch up to date and ask again. A subagent can't ask, so it reports back.
4. **Merge it** with a merge commit. CI refuses to publish if another merge landed first. Until CI has published it, merge nothing that changes `.github/workflows`, because GitHub may then refuse to create the release.
5. **Confirm it.** Check that `gh api repos/mazshakibaii/bevm/git/ref/tags/vX.Y.Z --jq .object.sha` prints the merge commit, and that `gh api repos/mazshakibaii/bevm/releases/tags/vX.Y.Z --jq .html_url` finds the release. Then install the tag from GitHub in a copy of the [example](../examples/embed) and run it. [embed.sh](../tools/ci/embed.sh) tests the same in CI, but nothing before this step uses the published address.

   ```bash
   cp -r examples/embed "$(mktemp -d)/app" && cd "$_"
   blood pkg add github:mazshakibaii/bevm@vX.Y.Z --path core/bevm
   blood run
   ```

6. **Update the example.** In a new pull request, copy `package.blood` and `package.lock` from there to `examples/embed` and update the install commands in the guides. In a last commit, set `sourceCommit` in [shared.ts](../apps/docs/src/lib/shared.ts) to the one before it, because the site links to the guides at that commit.

If the run fails or is cancelled, check for the tag and the release as in step 5. If the tag exists, it stays, and only a missing release page is left for the owner to add. If not, nothing is published, and later merges don't publish it either. For a passing fault, such as a failed download, re-run the failed jobs, or the whole run if no job started. A cloud session isn't allowed to, so there the agent asks the owner to press **Re-run jobs** on the run's page. The owner's yes still holds, because the commit and notes are the same. Don't re-run it once a newer version is out. For anything else, start again with a pull request that fixes the cause and changes the notes.

To call a release off or correct its notes while the run is going, merge the removal or the correction at once. Just before publishing, the run stops if its notes no longer match `main`. Corrected notes need a new yes, and their own run publishes them. Once the tag exists, it's too late for either.

## Pack

[The packer](../tools/release/package.py) combines the verified binaries, source and results from one clean commit. It writes a local directory and publishes nothing. Keep the bundle private until the [dependency notices](dependencies.md) are complete.

```bash
python3 -I -B tools/release/package.py build --verified ../verified --prepared "$S" --out ../candidate
```

Keep the printed `SEAL`, the SHA-256 of `SHA256SUMS`. Send it by a different route than the directory. The same commit, verification directory and Git version give the same bytes.

## Check a received copy

The first command needs no code from the package. Run it inside the directory:

```bash
echo "$SEAL  SHA256SUMS" | sha256sum --check --strict && sha256sum --check --strict --quiet SHA256SUMS
```

From a trusted checkout, `python3 -I -B tools/release/package.py verify DIR --seal "$SEAL"` also refuses unlisted files, links and a manifest that does not match.

## Contents

| Path | Content |
|---|---|
| `source.tar` | Every tracked file, including notices, with the commit ID in its header |
| `bin/` | `bevm-frame`, `bevm-tx`, `eth-trie`, `eth-tx` (Blood) and `native-precompile` (Rust) |
| `replay/` | Result rows, controls, step log, toolchain and digests of the replay |
| `MANIFEST.json` | Commit, versions, scope, prerequisites, provenance and limits |
| `verification.json` | Summary of the verification, with the tests that ran and those that did not |
| `README.txt`, `SHA256SUMS` | Usage instructions and a digest of every other file |

Directories and binaries have mode 0700, other files 0600. A copy may lose these modes.

## What it refuses

- Changed, untracked or hidden files in the checkout. Files that Git ignores are not packed and not reported.
- A replay of another commit or toolchain, missing files, extra binaries, links, or bytes that differ from the replay's digests.
- A summary that lacks a required test, skips one without permission or describes other binaries.
- Blood binaries that differ from the recorded digests.
- Rows that fail the committed `replay.sh --check`, other transaction results, a sample that is not 20 passes, or a control that did not fail as intended.

## Limits

- **Trust.** The checks catch partial, stale and accidentally changed runs. Someone who can rewrite the whole verification directory can make a consistent false one. Run the verification yourself on a machine you trust. The seal shows that a copy is unchanged. It is not a signature.
- **Rust paths.** `native-precompile` embeds build paths, which can show a user name. Its hash can differ between build directories.
- **Licences.** BEVM uses the [MIT License](../LICENSE). Before distributing binaries, use the [inventory](dependencies.md) to collect the notices for the crates in `native-precompile` and the code that Blood and Rust link in.

`python3 -B -m unittest tests.test_release_package` runs the packer and the real strict check on invented data. It needs no corpus or binaries.
