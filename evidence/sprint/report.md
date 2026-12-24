# Osaka prototype, final sprint check (#38)

**Question.** Does the integrated engine pass the whole frozen Osaka selection from a clean setup, and what does a small change cost to build?

**Answer.** Yes, on one x86-64 host. **All 14,664 frozen `state_test` cases pass** (13,849 accepted, 815 invalid), with none unsupported, failed or missing. No discrepancy remained, so this slice changes no engine code. It is a result on one selection for one profile. It is not Ethereum equivalence, a speed claim, or an approval.

## Results
| Check | Expected | Observed |
|---|---:|---:|
| Osaka `state_test`, Blood with the native precompile backend | 14,664 | 14,664 pass |
| Osaka `transaction_test` | 94 | 94 pass |
| #21 sample, original harness | 20 | 20 pass |
| Kit smoke frames, Blood against REVM, step by step | 235 | 235 agree |
| Precompile addresses that answered | 18 | 18, in 4,266 requests |
| REVM on the same corpus, rerun here | 14,661 | 14,661 pass, 2 fail, 1 unsupported, byte-identical to #29 |

**By stable key:** 14,664 pass → pass against the earlier run after #42. Against the [#34 join](../deployment/integration.md), 5 went from unsupported to pass, and #42 fixed them. [#30](../osaka-execution/report.md) had 8,121 unsupported.

**REVM's three non-passes** are limits of our adapter or its reason table, not shown to be REVM faults. `test_create_blobhash_tx` and `test_contract_create` are rejected with a message too generic to match. `test_high_gas_price_paris` does not fit the adapter's number type. Blood passes all three.

**Cold setup.** A separate Boat agent used an empty home, Cargo, uv and Blood caches and downloaded the archive. Preparing took 83 s and the replay 157 s. The rows and all four Blood binaries were identical. It ran the worker commits before this merge, on the same host with its installed toolchains. Its Rust binaries had other hashes, probably from embedded build paths.

## Controls and checks
| Control | Result |
|---|---|
| One gas unit too many; a wrong rejection reason | Each fails only its own sample case, as `gas-used` and `wrong-exception` |
| Backend with one output bit flipped, 532 precompile cases | 265 fail as `state-root`, exit 1 |
| No backend, the five #42 cases | 5/5 `unsupported`, exit 1 |
| [Deployment replay](../deployment/replay.sh) with spoiled gas, balance and logs | 14/14 tests, 3/3 caught |

| Check at `b5e87aa` | Result |
|---|---|
| `verify.sh` with native binaries and REVM | 259 run, 251 passed, 8 skipped. Kit 10/10 |
| `verify.sh` without them, as in CI | 259 run, 152 passed, 107 skipped. Kit 10/10 |
| `blood check`, `blood lint` | Clean, 0 findings |
| `blood test` on VM, native, native release, each from an empty store | 323/323 each |
| `framebuild`, then `compare.py` against REVM | Same binary as the replay, 8/8 frames agree |
| `test_trie` and `test_state_baseline` in `stateenv`; `test_tx` in `txenv` | 22/22; 17/17 |
| Cargo tests, precompile backend and REVM adapter | 15/15 |

**Skipped with native binaries:** 4 tests need benchmark binaries, 2 the private S05 pairs, 1 `DVP_RUNNER`. The pinned trie test ran separately. `tools/blood/check.sh` was not run here because it downloads. Its three commands passed.
**Red, then green:** the [replay](verify.md), [setup](../../docs/evm-replay.md) and [build](build-loop.md) scripts each failed first. `verify.sh` accepted a broken `prepare.sh` (exit 0). It now checks these scripts too (exit 2).

## Building and changing it
Medians of three with new stores, on a shared host: `bevm_tx` 5.0 s, all three command-line tools 12.4 s, one text edit 2.1 s, undoing it 0.30 s, no change 0.005 s. An earlier contended run took 14.5 to 21.3 s for the three. The precompile backend took 19 s once. The edit changed the hash and undoing it restored the hash. [Method and raw rows](build-loop.md).

| Binary | Bytes | Needs | SHA-256 |
|---|--:|---|---|
| `bevm-tx` | 497,928 | libc | `8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618` |
| `eth-trie` | 387,336 | libc | `a7e93dba933fefd88a96b9cb380528ed7525efee4c62aa63096e3498e5b8b87c` |
| `bevm-frame` | 354,568 | libc | `5aa629348d28353d122ed6e5db3f4596683fc89a58848cdd1f2330e31b113c27` |
| `eth-tx` | 338,184 | libc | `1dfb3b4ed506ac2332f4d95f601f199312db8bccf81a6cb452d7d5786cbc217e` |
| `native-precompile` (Rust) | 2,831,032 | libc, libgcc | `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153` |

**Friction:** parallel Blood commands need a store each, `XDG_CACHE_HOME` does not move every Blood cache, and `verify.sh` is green with 107 skips when no binaries are set.

## Replay
```sh
S=/tmp/bevm-env; bash tools/evm/prepare.sh "$S"; . "$S/env"     # used here: --offline --archive FILE --blood DIR
BASE=EARLIER/full.jsonl bash evidence/sprint/replay.sh "$PWD/../out"   # BASE is optional. 136 s here
b=$(realpath ../out)/bin; export TX_DECODE=$b/eth-tx BEVM_TX=$b/bevm-tx ETH_TRIE=$b/eth-trie BEVM_FRAME=$b/bevm-frame NATIVE_PRECOMPILE=$b/native-precompile
export STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python BEVM_STATE_PYTHON=$S/stateenv/bin/python
blood build hosted.cli.main --release -o $b/hosted; BEVM_HOSTED=$b/hosted bash tools/ci/verify.sh
blood check; blood lint; blood test --engine vm; blood test --engine native; blood test --engine native --release
python3 -B adapters/state/corpus_score.py $S/corpus29 --engine $STATE_REFERENCE --roots "$ROOT_PYTHON -B adapters/state/roots.py" --check-roots $ETH_TRIE \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json --out ../revm.jsonl --summary ../revm.json   # exit 1
$ROOT_PYTHON -B -m unittest tests.test_trie tests.test_state_baseline; $TX_PYTHON -B -m unittest tests.test_tx; bash evidence/deployment/replay.sh ../deployment; bash evidence/sprint/build-loop.sh ../build-loop
```
The spoiled backend is built as in the [precompile report](../precompiles/report.md). The private `checks.sh` holds the exact parallel run.
## Inputs, environment and spend
- **Commits:** base `dd07c30`; setup `e642b71`, replay `c390f76`, build `6e0961e`; replayed and checked in a clean clone at `b5e87aa448c3852241b36095ebba22152c6090d3`. Later commits change documents only. **References:** EELS `tests@v21.0.3` `391d8a05`, REVM v120 `6b2e655b`.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang 18.1.3-1ubuntu1, libLLVM 20.1.2-0ubuntu1~24.04.3, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8, rustc 1.97.1, Python 3.12.3. Ubuntu 24.04.4, Linux 7.0.0-44, x86-64, 8 AMD EPYC CPUs.
- **Flags, traced:** `-O3 -march=x86-64-v3 -ffp-contract=off -ffunction-sections -fdata-sections -faddrsig -fPIC --target=x86_64-unknown-linux-gnu`; link `--gc-sections --build-id=none -z relro -z now -z pack-relative-relocs -s`. Cargo: `--release --locked`; the backend uses thin LTO.
- **Rows:** `full.jsonl` `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64`, REVM `508cb90352b1781168422f8f4987b90d11da5a01e4883c67d10bfc003e5b4594`. [Archive hashes](archives.sha256): the host verified the first twelve. `/tmp/evidence38.tgz` is for the host to save as `runs/evm-sprint/evidence38.tgz` and is not yet confirmed.
- **Spend:** about 17 minutes of issue wall from 03:46:11 UTC. Aggregate worker effort is estimated at 40 minutes. Tokens and cost are unavailable. Nothing was purchased.

## Limits
- **Shared code.** Blood and REVM use the same `revm-precompile`, so their agreement says nothing about that arithmetic. The EELS fixtures are the independent check. Sender recovery is Python.
- **Trust:** Blood, Clang, Rust, the bridge, the backend, pinned Python packages without file hashes, and EELS. Replaying a case for each precompile answer is a test design whose work grows with the square of the calls.
- **Not covered:** blocks, system calls, networking, blob proofs, return data (fixtures publish none), fuzzing, other profiles as a scored corpus, arm64, a second machine. Missing state and engine limits stay `unsupported`.
- CI has no corpus or native binaries. No throughput was measured, and S05's timing controls failed.

## Next decision
**Pending:** host PR, CI and reviews, then the named gate owners. All nine gates stay open, and [G1](../S08/G1.md) still recommends stopping. The smallest useful technical step, if separately authorised, is this replay on a second machine with an independent precompile implementation.
