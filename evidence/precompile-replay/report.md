# Precompile replay limit (#42)

**Question.** Why does the bridge still refuse five Osaka fixtures, and can it finish them with every replay bound kept?

**Answer.** The bridge stopped a case after 64 engine runs, so 63 answers. Blood itself accepts 1,024. Four `g1msm` cases need 64 answers and `test_ecrecover_short_buff` needs 160. The bridge now allows the 1,025 runs that 1,024 answers need. All five pass. Blood passes **9,763 of 14,664** frozen Osaka `state_test` cases, up from 9,758. The other **4,901 stay `unsupported`**. This is not Osaka parity or a release claim.

## Results
| Per-case change from #35, all 14,664 IDs and keys matched | Cases |
|---|---:|
| pass → pass | 9,758 |
| unsupported → pass, exactly the five below | 5 |
| unsupported → unsupported | 4,901 |

| Key | Case | Runs, old → new |
|---|---|---|
| `84faf73aeea47e4f` | `test_ecrecover_short_buff` | 64, refused → 161 |
| `f9cef2b5e649a230` | `g1msm` `discount_table_1_of_4`, insufficient gas | 64, refused → 65 |
| `3838bbc7d3f49ddd`, `b63ec112acd1d1a7` | the same table, one byte too long and too short | 64, refused → 65 |
| `c3b7bb73356fcc0b` | the same table, exact gas | 64, refused → 65 |

**Still unsupported, by first reason:** contract creation 2,150, type 4 796, type 3 699, `CREATE` 541, `CREATE2` 372, `SELFDESTRUCT` 288, `currentExcessBlobGas` 27, delegated sender 15, other call opcodes 13. No case now stops on `precompile rounds`. Creation belongs to #34, types 3 and 4 to #36.

## Bounds
Unchanged: 4 MiB and 16,777,216 gas per call, 64 MiB per case, 55 s for all runs of a batch, and an exit 2 when an answered request comes back. Only the run count changed. The rule reads no fixture name or address. See [precompiles.md](../../docs/precompiles.md).

| Control | Result |
|---|---|
| Old bridge (#35) on the five | 0/5, all `precompile rounds` |
| New bridge, no backend, on the five | 0/5, all `unsupported` |
| Spoiled output, gas, halts on the five | 1, 2 and 3 fail. Together they fail all five |
| New tests on the old bridge | Red: both answer-limit tests of 13 |
| No-progress check removed | Red: both no-progress subtests |
| Real engine, 1,024 and 1,025 calls | Accepted; `unsupported`, refused by Blood |
| Real engine, answer with wrong address, gas or input | Ignored, the same request comes back |
| Real engine, backend stalled, 2 s limit | Exit 2 after 2.0 s, no replies |
| REVM on the full corpus, with reason tables | 14,661 of 14,664, as in #29, and 5/5 here. It passes 9,760 of Blood's 9,763. The other 3 are its known 2 fails and 1 unsupported |

## Checks on the merged tree
| Check | Result |
|---|---|
| `blood check`, `blood lint`; `blood test` on VM and native | Clean; 252/252 each |
| `tools/ci/verify.sh` with native binaries, REVM comparisons included | 237 run, 228 passed, 9 skipped. Kit 10/10 |
| `tools/ci/verify.sh` without them, as in CI | 237 run, 171 passed, 66 skipped. Kit 10/10 |
| Bridge tests, within the first run | 13/13, none skipped |
| Clean clone: build, then full corpus | Same binaries, `full.jsonl` byte-identical |

The 9 skips: 4 bench, 2 private S05 pairs, `DVP_RUNNER`, the pinned trie and `BEVM_HOSTED`. `tools/blood/check.sh` was not run because it downloads.

## Limitations
- **Replay work is quadratic.** One case of 1,024 calls took 3.7 s and 8 took 18.9 s. A batch of 64 hit the 55 s limit and exited 2. The scorer then splits the batch, up to `--isolate` cases. The slowest corpus batch took 2.2 s.
- The fake limit test makes 1,025 runs and adds about 30 s to CI.
- Blood and REVM share `revm-precompile`, so their agreement says nothing about precompile arithmetic. The EELS fixtures are the independent check.
- The two limits are separate constants. The real-engine test catches drift, but CI skips it without native binaries.

## Inputs, environment and spend
- **Commits:** base `fd9f63f668965c4d98600a6ecddea5e0c26d3330`, worker `563ce71a40da464c64f5d5a289115e31786c36a0`, merged and replayed `4b2c52d7af347907d14c23e01b9f776e3003888e`, no conflicts. Later commits change only this report.
- **References:** EELS, REVM and corpus pins are those of [#35](../precompiles/report.md) and [#29](../osaka-corpus/report.md). `bevm-tx`, `eth-tx`, `eth-trie`, `native-precompile` and `state-reference` have the SHA-256 values listed in #35.
- **SHA-256:** base `full.jsonl` `e627cbdd1e1df69ed06947d72795abbab6067fa98832f00da9a97afcafd31bf2`, new `c307a873714848e833910d90e11382110a29af848facb960d35dd602cdead230`.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang 18.1.3 (1ubuntu1), `BLOOD_LIBLLVM` set to `libLLVM.so.20.1`, GNU ld 2.42, glibc 2.39-0ubuntu8.8, rustc 1.97.1. **Flags:** `blood build --release`, `BLOOD_CPU` unset; `cargo build --release --offline --locked`. The exact Clang and linker command lines were not traced.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64, 8 CPUs, Python 3.12.3.
- **Spend:** about 17 minutes of issue wall from 03:23:15 UTC. Aggregate effort is estimated at the same: 6 for one worker, the rest integration. Token use and cost are unavailable.
- **Logs:** `/tmp/evidence42.tgz`, SHA-256 `4e65b2fb3914c7392538ec78d50d9dec87e3f89fbe58ac05f6a8fb80de049442`, for the host to save as `runs/evm-sprint/evidence42.tgz`. Not yet confirmed. It holds rows, summaries, logs and `limits.py`.

## Clean replay
About 32 s to build and 45 s for the full corpus. Needs the local `~/sprint` folders named in #35.
```sh
git clone ~/sprint/42-merge ~/sprint/NEW && cd ~/sprint/NEW && . ~/sprint/env; S=~/sprint; d=$(dirname "$BEVM_FRAME"); framebuild
cargo build --release --offline --locked --manifest-path adapters/precompile/Cargo.toml --target-dir $d/pc
for x in bevm_tx:bevm-tx eth_tx:eth-tx eth_trie:eth-trie; do blood build ${x%:*}.cli.main --release -o $d/${x#*:}; done
export TX=$d/eth-tx BEVM_TX=$d/bevm-tx TRIE=$d/eth-trie NATIVE_PRECOMPILE=$d/pc/release/native-precompile BASE=$S/merged35/full.jsonl
bash evidence/precompiles/run.sh $d/full42      # exit 0: nothing got worse
five="--key 84faf73aeea47e4f --key f9cef2b5e649a230 --key 3838bbc7d3f49ddd --key b63ec112acd1d1a7 --key c3b7bb73356fcc0b"
bash evidence/precompiles/run.sh $d/five $five  # 5/5. For the red result run it in a checkout of fd9f63f
# Spoiled backend, KIND is output, gas or halted. Exit 1:
printf '#!/bin/sh\nexec python3 -B %s/evidence/precompiles/spoil.py KIND %s\n' "$PWD" $NATIVE_PRECOMPILE > $d/spoiled; chmod +x $d/spoiled
NATIVE_PRECOMPILE=$d/spoiled bash evidence/precompiles/run.sh $d/spoiled-five $five
export TX_DECODE=$TX ETH_TRIE=$TRIE STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native
```

**Pending:** host PR, CI, separate reviews and any gate approval. **Open:** #34, #36 and an independent precompile implementation.
