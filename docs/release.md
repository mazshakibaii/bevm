# Private preview package

[package.py](../tools/release/package.py) packs one clean commit and its own whole verification into a private directory. The result is an **unapproved research preview** for Linux x86-64-v3 and synthetic data. It passes no gate. The script works offline, runs none of the packed binaries and creates no tag, release or upload.

## Verify

Start from a clean checkout of the final commit, with the [listed tools](evm-replay.md#prerequisites) installed. The output must be a new directory outside the checkout.

```bash
S=/tmp/bevm-env
bash tools/release/verify.sh ../verified --prepared "$S" --expect evidence/release-readiness/engine.sha256
```

[verify.sh](../tools/release/verify.sh) prepares the pinned dependencies in `$S`, builds the release binaries and runs every required test and the whole Osaka replay on those files. It writes `summary.json` only if all of it ran and passed. [tests.json](../tools/release/tests.json) lists the Python tests that must run and the few historical ones that may be absent. The logs are in `../verified/logs`.

`--expect` also requires the four Blood binaries to match the [recorded digests](../evidence/release-readiness/engine.sha256). If they differ, the message says whether `core/`, libLLVM or neither changed. After an intended engine change, run without `--expect`, copy `engine.sha256` from the output to `evidence/release-readiness/` and commit it. Then verify the new commit.

## CI

On GitHub-hosted Ubuntu 24.04, Clang can select a newer GCC installation than the one used for the recorded binaries. Its startup objects leave a compiler version in the ELF `.comment` section. CI [pins the GCC files](../tools/ci/pin-gcc.sh) in a temporary directory and still compares every byte. To reproduce that environment on Ubuntu 24.04 x86-64, run the verification above in a shell with this setup.

```bash
work=$(mktemp -d)
bash tools/ci/pin-gcc.sh "$work/gcc"
export PATH="$work/gcc/bin:$PATH"
```

CI runs the same command on every push to `main` or `integration/**`, every manual run and every pull request, with one exception. It is left out when each file that a pull request changes is a Markdown file (`*.md`) or lies in `.agents/`. [scope.sh](../tools/ci/scope.sh) decides this, and in doubt the command runs. The `release gate` job is the one to require.

## Pack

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
| `README.txt`, `SHA256SUMS` | Warning and check, digest of every other file |

Directories and binaries have mode 0700, other files 0600. A copy may lose these modes.

## What it refuses

- Changed, untracked or hidden files in the checkout. Files that Git ignores are not packed and not reported.
- A replay of another commit or toolchain, missing files, extra binaries, links, or bytes that differ from the replay's digests.
- A summary that lacks a required test, skips one without permission or describes other binaries.
- Blood binaries that differ from the recorded digests.
- Rows that fail the committed `replay.sh --check`, other transaction results, a sample that is not 20 passes, or a control that did not fail as intended.

## Who decides

Packing a preview approves nothing. The [handover](../parity/BEVM-Handover.md) assigns each gate to a role and requires dated evidence, an accountable owner and an independent reviewer.

| Decision | Owner in the handover |
|---|---|
| G0, trust the measurements | QA lead |
| G1, fund a BEVM slice | VM lead |
| G2, expand execution coverage | Execution lead |
| G3, adopt BEVM as an embedded engine | Performance + assurance |
| G8, promote a named deployment | Release board |

The handover lists G4 to G7 too. No person is recorded here as holding these roles, and no gate has been approved.

## Limits

- **Trust.** The checks catch partial, stale and accidentally changed runs. Someone who can rewrite the whole verification directory can make a consistent false one. Run the verification yourself on a machine you trust. The seal shows that a copy is unchanged. It is not a signature.
- **Rust paths.** `native-precompile` embeds build paths, which can show a user name. Its hash can differ between build directories.
- **Licences.** BEVM uses the [MIT License](../LICENSE). The vendored skills carry separate [MIT notices](../.agents/README.md). Before distributing binaries, use the [inventory](dependencies.md) to collect the notices for the crates in `native-precompile` and the code that Blood and Rust link in.

`python3 -B -m unittest tests.test_release_package` runs the packer and the real strict check on invented data. It needs no corpus or binaries.
