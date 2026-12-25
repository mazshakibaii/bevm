# Verify and package BEVM

BEVM is available as [MIT-licensed source](../LICENSE). To run the example, use the [quickstart](../README.md#get-started). To check a build or create a local Linux x86-64-v3 package, follow the steps below.

## Verify

Start from a clean checkout of the final commit, with the [listed tools](evm-replay.md#prerequisites) installed. The output must be a new directory outside the checkout.

```bash
S=/tmp/bevm-env
bash tools/release/verify.sh ../verified --prepared "$S" --expect evidence/release-readiness/engine.sha256
```

[verify.sh](../tools/release/verify.sh) prepares the pinned dependencies in `$S`, builds the release binaries and runs every required test and the whole Osaka replay on those files. It writes `summary.json` only if all of it ran and passed. [tests.json](../tools/release/tests.json) lists the Python tests that must run and the few historical ones that may be absent. The logs are in `../verified/logs`.

`--expect` also requires the four Blood binaries to match the [recorded digests](../evidence/release-readiness/engine.sha256). If they differ, the message says whether `core/`, libLLVM or neither changed. After an intended engine change, run without `--expect`, copy `engine.sha256` from the output to `evidence/release-readiness/` and commit it. Then verify the new commit.

## CI

On GitHub-hosted Ubuntu 24.04, Blood can pick LLVM's LLD in place of GNU ld, and Clang can select newer GCC startup files. Both change the binary hashes. CI adds `--pin-linker` to the verification command above. It selects GNU ld.bfd and [downloads verified GCC 13 files](../tools/release/pin-linker.sh) into the output directory without changing the host. Use that flag to reproduce CI on Ubuntu 24.04 x86-64. It requires network access.

CI runs the same command on every push to `main` or `integration/**`, every manual run and every pull request, with one exception. It is left out when each file that a pull request changes is a Markdown file (`*.md`). [scope.sh](../tools/ci/scope.sh) decides this, and in doubt the command runs. The `release gate` job is the one to require, because GitHub counts a skipped `native` as passed.

Jobs run on GitHub-hosted runners. The Actions variable `BEVM_RUNNER=boat` moves them to Boat. Deleting it moves them back.

After it, the same job builds and tests the [standalone program](standalone.md#test) on the prepared fixtures. A failure there fails the job and the gate. The program is not part of the package below, and CI does not compare its digest. CI does compare the [bevm_native](../standalone/bevm_native/README.md#the-archive) archive with what its pinned sources give.

## Tag

A tag is what `blood pkg add github:mazshakibaii/bevm@vX.Y.Z --path core/bevm` installs. Only the owner approves one. A published tag must never move, because projects lock its commit.

1. Set `version` in [core/bevm/package.blood](../core/bevm/package.blood) in a pull request. The tag is that version with a `v` in front.
2. After the merge, CI [verifies](#ci) the merge commit. If that passes and the version has no tag yet, [release.yml](../.github/workflows/release.yml) asks the owner for approval. Check the tag and the commit in the name of the job. If another commit is merged first, the request moves to that one.
3. Approve it under **Review deployments** on the run. The workflow creates the tag, installs it from GitHub in a copy of the [example](../examples/embed) and runs it. Nothing before this step uses the published address.
4. In a new pull request, pin the [example](../examples/embed) to the tag and update the install commands in the guides:

   ```bash
   (cd examples/embed && blood pkg add github:mazshakibaii/bevm@v0.1.0 --path core/bevm)
   ```

The approval comes from the `release` environment in the repository's settings, which must have the owner as a required reviewer. Without one the workflow stops before the tag. It guards this workflow only. Anyone who can push to the repository can still create a tag by hand.

To tag by hand, verify the commit, then run `git tag v0.1.0 COMMIT` and `git push origin v0.1.0`. `bash tools/ci/embed.sh https://github.com/mazshakibaii/bevm.git` checks the published tag.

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
