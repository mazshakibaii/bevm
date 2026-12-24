# Blood edit loop (#38)

How long does a small change to a BEVM command take to build, and is the result the same every time? Measured 24 December 2026 at `dd07c30` (`core` tree `d6e4256`), Blood 0.0.21, `--release`, target x86-64 Linux.

## Results

Seconds, three samples, each with new Blood stores, caches and `HOME`. [Raw rows](build-loop.tsv).

| Step | 1 | 2 | 3 |
|---|--:|--:|--:|
| `bevm_tx` from empty stores | 5.002 | 5.287 | 4.879 |
| then `eth_tx`, same store | 3.072 | 3.313 | 3.240 |
| then `eth_trie`, same store | 4.810 | 3.763 | 3.994 |
| **All three, sum** | 12.884 | 12.363 | 12.113 |
| `bevm_tx`, no change | 0.006 | 0.005 | 0.005 |
| `bevm_tx`, no change, output deleted | 3.301 | 2.593 | 2.819 |
| `bevm_tx`, usage text edited | 2.183 | 2.098 | 2.105 |
| `bevm_tx`, edit undone | 0.286 | 0.298 | 0.302 |

The edit is one string in `bevm_tx/cli.blood`. The binary's hash changed and it printed the new text. Undoing it gave the original hash and text.

| Binary | Bytes | SHA-256, identical in every build |
|---|--:|---|
| `bevm_tx` | 497,928 | `8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618` |
| `eth_tx` | 338,184 | `1dfb3b4ed506ac2332f4d95f601f199312db8bccf81a6cb452d7d5786cbc217e` |
| `eth_trie` | 387,336 | `a7e93dba933fefd88a96b9cb380528ed7525efee4c62aa63096e3498e5b8b87c` |

Blood already strips release output, so `strip` saves nothing. Each binary needs only `libc.so.6` and the system loader. Each ran from an empty directory with no environment. `eth_trie` gave the published empty trie root and empty list hash, `eth_tx` refused transaction type 0, and `bevm_tx` printed its usage with exit status 2.

**Precompiles need a second program.** `bevm_tx` has the same binary with and without `--native`. Without it, precompile calls are `unsupported`. With it, answers come from `native-precompile`, a Rust program around `revm-precompile`: 2,831,032 bytes, `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153`, needing libc, libgcc and the loader. One offline build into an empty target took 18.96 s with five jobs and matched the existing binary. The script does not time it. With the table's median that is about 31 s for the whole stack, a sum of separate runs. It is a different program and compiler, so this is not a Blood and Rust comparison.

## Replay

```sh
bin=$(bash tools/blood/install.sh)    # downloads the pinned compiler if absent
PATH="$bin:$PATH" bash evidence/sprint/build-loop.sh NEW_DIR   # about a minute
(cd adapters/precompile && CARGO_TARGET_DIR=NEW_TARGET CARGO_INCREMENTAL=0 CARGO_BUILD_JOBS=5 cargo build --release --offline --locked)
```

It also needs Git, GNU coreutils and tar, binutils and Clang. If `$S/env` exists it is loaded first.

| Variable | Default | Use |
|---|---|---|
| `SAMPLES` | 3 | Samples |
| `BLOOD_CC` | `clang-18` | C compiler and linker driver |
| `BLOOD_JOBS` | 2 | Blood jobs |
| `BLOOD_LIBLLVM` | Blood's own search | Set here to LLVM 20.1.2, `libLLVM.so.20.1` |

The script builds `git archive HEAD`, never the checkout, and leaves its last binaries in `NEW_DIR/bin`. It stops at a wrong hash, output or exit status.

Host: 8-CPU AMD EPYC cloud VM, 15 GiB, Ubuntu 24.04, Clang 18.1.3, GNU ld 2.42, glibc 2.39, Rust 1.97.1.

## Checks

- **Red:** before the edit was written, the script exited 1 with `the edit did not change the binary`.
- `test_tx`, `test_trie` and `test_precompile_bridge` with these binaries: 37 run, 1 skipped, no failures. `blood test --engine vm`: 323 passed.
- An earlier version, run with a new `HOME` and only `PATH` and `SAMPLES` set, passed with the same hashes.

## Limits

- **The host was shared.** Other work kept the load at 5 to 7 on 8 CPUs, as the raw rows show. An earlier three-sample run was slower: 5.9 to 10.9 s for the first build, 14.5 to 21.3 s for all three and 2.3 to 3.6 s for the edit. That run shared Blood's small `~/.cache/blood` between samples, which `XDG_CACHE_HOME` does not move. Each sample now has its own `HOME`.
- "Empty stores" still means an installed compiler with its shipped standard library, and files already in the system's memory cache.
- The undone edit may reuse objects from the first build. The no-change time only shows that Blood skipped the build.
- One text edit says little about engine changes. Three samples on one x86-64 host do not support percentiles, and arm64 is untested.
- Matching hashes cover one machine and compiler, with different source and store paths.

Spend: about 10 minutes of one worker, no purchases.
