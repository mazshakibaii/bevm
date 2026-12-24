# Private preview package

[package.py](../tools/release/package.py) packs one clean commit and its own strict Osaka replay into a private directory. The result is an **unapproved research preview** for Linux x86-64-v3 and synthetic data. It passes no gate. The script works offline, runs none of the packed binaries and creates no tag, release or upload.

## Build

Start from a clean checkout of the final commit, with [prepared dependencies](evm-replay.md) in `$S`. Replay that exact commit, then pack it. Both outputs must be new directories outside the checkout.

```bash
S=/tmp/bevm-env; . "$S/env"
bash evidence/sprint/replay.sh ../replay
python3 -I -B tools/release/package.py build --replay ../replay --prepared "$S" --out ../candidate
```

Keep the printed `SEAL`, the SHA-256 of `SHA256SUMS`. Send it by a different route than the directory. The same commit, replay directory and Git version give the same bytes.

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
| `README.txt`, `SHA256SUMS` | Warning and check, digest of every other file |

Directories and binaries have mode 0700, other files 0600. A copy may lose these modes.

## What it refuses

- Changed, untracked or hidden files in the checkout. Files that Git ignores are not packed and not reported.
- A replay of another commit or toolchain, missing files, extra binaries, links, or bytes that differ from the replay's digests.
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

- **Trust.** The checks catch partial, stale and accidentally changed replays. Someone who can rewrite the whole replay directory can make a consistent false one. Run the replay yourself on a machine you trust. The seal shows that a copy is unchanged. It is not a signature.
- **Rust paths.** `native-precompile` embeds build paths, which can show a user name. Its hash can differ between build directories.
- **Licences.** This is an inventory, not legal advice. The repository has no licence file of its own. The vendored skills carry [MIT notices](../third_party/README.md). Cargo metadata for the locked Linux dependencies of `native-precompile` lists mostly MIT and Apache-2.0, and also BSD, Zlib, CC0-1.0 and MPL-2.0 (`fastrlp`). That list includes build-time crates. The package does not collect the notices of those crates, or of code that Blood and Rust link in. Settle the repository licence and these notices before any external redistribution.

`python3 -B -m unittest tests.test_release_package` runs the packer and the real strict check on invented data. It needs no corpus or binaries.
