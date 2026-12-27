# EVM replay on a clean Linux machine

[prepare.sh](../tools/evm/prepare.sh) builds the pinned dependencies of the EVM checks once, under a directory you choose. Any number of checkouts at this revision can share it. [verify.sh](../tools/release/verify.sh) calls it for a [release verification](release.md#verify). Run it yourself for the replay on its own or for faster checks. It needs no credentials and installs nothing globally.

## Prerequisites

Linux x86-64 with an x86-64-v3 CPU, Git, curl, jq, GNU coreutils and binutils, Python 3.11+ as `python3`, a Python 3.12 that uv can find, uv, rustc and Cargo 1.97.1, `clang-18` and libLLVM 20.1 (Ubuntu 24.04 packages `clang-18` and `libllvm20`). Allow 5 GB of disk, and 3.6 GB more for the [block tests](standalone.md#test). With rustup, select the compiler for the shell with `export RUSTUP_TOOLCHAIN=1.97.1`.

## Prepare and replay

From the repository root:

```bash
S=/tmp/bevm-env                     # absolute and outside the checkout
bash tools/evm/prepare.sh "$S"
. "$S/env"                          # exports S and the pinned toolchain
bash evidence/sprint/replay.sh OUTDIR
```

For a release, or for proof that the native tests ran as well, use the [one command](release.md) that includes both steps.

Source `$S/env` in bash, from the root of each checkout, in every new shell. It gives each checkout path its own Blood store and caches under `$S`, sets `BEVM_FRAME` and `REVM_FRAME`, and defines `framebuild`, which builds `$BEVM_FRAME`.

| Option | Effect |
|---|---|
| `--archive FILE` | Link a local EELS `fixtures.tar.gz` (945 MB) instead of downloading it. Keep the file in place. |
| `--blood DIR` | Copy an unpacked Blood 0.0.24 release instead of running [install.sh](../tools/blood/install.sh). |
| `--offline` | Use no network. A first run then needs both options above and filled uv and Cargo caches. `UV_CACHE_DIR` and `CARGO_HOME` are respected. |

## What it makes

| Path under `$S` | Pin |
|---|---|
| `blood` | Release SHA-256 in `install.sh`, then a digest over every unpacked file |
| `fixtures.tar.gz` | Size and SHA-256 in [release.json](../parity/data/release.json), checked before reading |
| `stateenv`, `txenv` | The wheels in [stateenv.txt](../tools/evm/stateenv.txt) and [txenv.txt](../tools/evm/txenv.txt), each by SHA-256. The versions are those of the [DvP](../experiments/dvp/requirements.txt) and [transaction](../adapters/tx/requirements.txt) lists |
| `target/release/revm-frame`, `state-target/release/state-reference`, `pc-target/release/native-precompile` | `cargo build --release --locked`, REVM v120 `6b2e655b` |
| `osaka`, `corpus29` | The 20-case sample and the full Osaka corpus, checked against their [recorded digests](../evidence/osaka-corpus/report.md) |
| `amsterdam` | The full Amsterdam corpus, checked against its [recorded digests](../evidence/amsterdam-corpus/report.md) |
| `older` | The corpora of the 13 forks from Frontier to Prague, checked against their [recorded digests](../evidence/older-forks-corpus/report.md). They take 0.6 GB. |
| `blocks` | Every block test from Paris to Amsterdam, checked against its [recorded digests](../evidence/block-corpus/report.md) before each use. Only [standalone.sh](../tools/release/standalone.sh) makes it. 3.6 GB. |

A rerun verifies finished parts, keeps them and builds what is missing. If a part differs from its pin, the script exits 2 and leaves it alone. Inspect that part, move it away and rerun. It also refuses a non-empty directory it did not create. Cargo rebuilds its binaries if the adapter sources change.

## Limits

- arm64 is not supported here.
- The wheel hashes were taken from the package index on 24 December 2026. They show that a later download is the same file, not that the file is good. A rerun compares the list that an environment came from and its versions. It does not hash the installed files again.
- A `stateenv` or `txenv` from before the hashes is refused. Move both away and rerun. With a filled uv cache that takes seconds.
- `txenv` leaves out `coincurve`, which only the vector generators need.
- Rust binaries embed build paths. Their hashes can differ between directories.
- Preparing proves the inputs, not the engine. The replay and the [corpus scoring](../adapters/state/README.md) do that. To compare BEVM with REVM and Geth on transactions that no fixture holds, see [generated transactions](../adapters/fuzz/README.md).
