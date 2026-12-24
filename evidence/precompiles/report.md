# Native precompiles (#35)

**Question.** Can Blood run the Osaka precompiles through a pinned native backend, with the right dispatch, gas and rollback, without losing an explicit unsupported outcome?

**Answer.** Yes, for cases that need no other missing feature. Blood passes **9,758 of 14,664** frozen Osaka `state_test` cases, up from 6,543. The other **4,906 stay `unsupported`**. None failed, crashed or went missing, no pass was lost, and no root mismatch is known. This is not Osaka parity or a release claim.

## Results
| Per-case change from #30 | Cases |
|---|---:|
| pass → pass | 6,543 |
| unsupported → pass | 3,215 |
| unsupported → unsupported | 4,906 |

No case changed any other way. Accepted cases: 9,294 of 13,849 pass. Invalid: 464 of 815. A pass needs matching status, gas, logs, post-state and state root, with roots from Python and Blood. A clean clone gave an identical `full.jsonl`.

| Family: pass / all | |
|---|---|
| Frontier precompiles 283/283, identity 32/32, BLAKE2F 73/73 | BN254 add and mul 176/176, pairing 195/195 |
| BLS12-381 1,009/1,013 | P256VERIFY 391/397 |
| MODEXP: EIP-7823 23/23, EIP-7883 165/168, **EIP-198 0/47** (all stop at `CREATE`, #34) | `stPreCompiledContracts` 463/463, `stPreCompiledContracts2` 75/76, `stZeroKnowledge` 24/24 |

The corpus sent the backend 4,065 requests, repeated across batches, covering all 18 addresses. The fewest were 50, for `0x10`.

**Still unsupported, by first reason.** Contract creation 2,150, type 4 transactions 796, type 3 699, `CREATE` 541, `CREATE2` 372, `SELFDESTRUCT` 288, `currentExcessBlobGas` 27, delegated sender 15, other call opcodes 13, all in EIP-7702 tests, and **precompile rounds 5**. Those five need more than 63 dependent answers: `test_ecrecover_short_buff` and four `g1msm` `discount_table_1_of_4` cases. Creation belongs to #34, types 3 and 4 to #36.

## Trust and replay bounds
- **Shared backend.** Blood and REVM both use `revm-precompile`. Their agreement **says nothing about precompile arithmetic**. The EELS fixtures are the independent check, along with 57 backend vectors. The KZG vector is c-kzg's, taken from REVM's tests.
- **Dispatch is Blood's own:** address choice, input, gas, the 63/64 rule, value, touch, rollback and output copy. No EVM runs in the backend, and the bridge reads no fixture or oracle.
- **Replay.** Blood stops with a request, and the bridge reruns the whole case with the answer. Limits: 64 runs per case, 4 MiB and 16,777,216 gas per call, 64 MiB per case, 55 s per batch. Most precompile cases took 2 runs, the longest passing ones 46. It is a test method, not a production design. See [precompiles.md](../../docs/precompiles.md).

## Controls, red and green
| Control | Result |
|---|---|
| Bridge without a backend, full corpus | Byte-identical to #30: 6,543 pass, 8,121 unsupported |
| Real backend, one output bit flipped | 265 of 532 fail on state root |
| Real backend, one gas less charged | 386 of 532 fail on gas |
| Halts turned into successes | 114 of 532 fail: 98 gas, 16 state root |
| REVM on the same corpus, with reason tables | 14,661 of 14,664, as in #29. It passes 9,755 of Blood's 9,758. The other 3 are its known 1 unsupported and 2 `unclassified-rejection` |
| #21 sample | 19 of 20. The other is creation, unsupported |

The spoiled runs use `eip196_ec_add_mul`, `frontier/precompiles` and `eip152_blake2`: 532 cases, all passing with the real backend. Workers report red first for the backend (5 of 6 tests) and the bridge, and 5 backend and 5 bridge mutants caught. Dispatch caught 5 of 6; they judged the sixth equivalent. I did not rerun the mutants.

## Checks on the merged tree
| Check | Result |
|---|---|
| `blood check`, `blood lint`; `blood test` on VM, native release and dev | Clean; 252/252 each |
| Backend `cargo test` and clippy; bridge tests | 7/7, clean; 8/8, none skipped |
| `tools/ci/verify.sh` with native binaries, REVM comparisons included | 232 run, 223 passed, 9 skipped. Kit 10/10 |
| `tools/ci/verify.sh` without any of them, as in CI | 232 run, 168 passed, 64 skipped. Kit 10/10 |

The 9 skips: 4 bench, 2 private S05 pairs, `DVP_RUNNER`, the pinned trie (run separately, 7/7) and `BEVM_HOSTED` (not run). `tools/blood/check.sh` was not run because it downloads.

## Inputs, environment and spend
- **Commits:** base `ab494b6`, backend `c2eb6ca`, dispatch `498c717`, bridge `73aa0fa`, merged `3d089b1` with no conflicts, replayed at `0986b81`. Later commits change only this report.
- **References:** EELS `tests@v21.0.3`, source `391d8a05d5cb182542ac7e7330c858b6ee03f990`. REVM and `revm-precompile` 43.0.3 at `6b2e655b91f21c3a21770bed78def5b379ed1d17`, default features. Corpus digests are those of [#29](../osaka-corpus/report.md).
- **SHA-256:**
  - `bevm-tx` `934e94694529ccb59fb10cbbd5d72076025b7d3be287b4a4ca4396a362faafb8`
  - `eth-tx` `380449830846485858413b4099f4cef1ac87f3d476c312a0e30577f2ed84819d`
  - `eth-trie` `f018dd3f69bb4914cc8087139a09f81a38149ea12b35837b22bacd1b4c74cbfa`
  - `native-precompile` `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153`
  - `state-reference` `b3d64ea32a9a9e8c490fdd3fa47f1c3e8ddf5261ce9b785188584bf04885fc16`
  - `full.jsonl` `e627cbdd1e1df69ed06947d72795abbab6067fa98832f00da9a97afcafd31bf2`
  - `full.json` `b8a934647ee1063dac923f2c2c6e6d4150d043e49cdf93463f0efc9db40be36a`
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang and LLVM 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8, rustc 1.97.1. `BLOOD_LIBLLVM` names 20.1.2. **Flags:** `blood build --release`, `BLOOD_CPU` unset; `cargo build --release --offline --locked`. The exact Clang and linker command lines were not traced.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64 AMD EPYC, 8 CPUs, Python 3.12.3.
- **Spend:** about 17 minutes of issue wall from 02:59:30 UTC. Worker effort is estimated at 13 minutes over three lanes, plus 9 for integration. Token use and cost are unavailable.
- **Logs:** `/tmp/evidence35.tgz`, SHA-256 `16e2bc46a44de40395f8fe1fcb77148418a8d974eb35b3e99ffcf862601815df`, for the host to save as `runs/evm-sprint/evidence35.tgz`. Not yet confirmed. It holds rows, summaries and logs.

## Clean replay
`~/sprint/commands35 [targeted|full]` does the build and corpus steps.
```sh
. ~/sprint/env; S=~/sprint; d=$(dirname "$BEVM_FRAME"); framebuild
cargo build --release --offline --locked --manifest-path adapters/precompile/Cargo.toml --target-dir $d/pc
for x in bevm_tx:bevm-tx eth_tx:eth-tx eth_trie:eth-trie; do blood build ${x%:*}.cli.main --release -o $d/${x#*:}; done
export TX=$d/eth-tx BEVM_TX=$d/bevm-tx TRIE=$d/eth-trie NATIVE_PRECOMPILE=$d/pc/release/native-precompile
bash evidence/precompiles/run.sh NEW_DIR --jobs 3      # about 65 s. Exit 0: nothing got worse. Add --group to filter
# Spoiled backend, KIND is output, gas or halted. Exit 1:
printf '#!/bin/sh\nexec python3 -B %s/evidence/precompiles/spoil.py KIND %s\n' "$PWD" $NATIVE_PRECOMPILE > $d/spoiled; chmod +x $d/spoiled
NATIVE_PRECOMPILE=$d/spoiled bash evidence/precompiles/run.sh NEW_DIR --group byzantium/eip196_ec_add_mul --group frontier/precompiles --group istanbul/eip152_blake2
export TX_DECODE=$TX ETH_TRIE=$TRIE STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native --release
```

**Pending:** host PR, CI, separate reviews and any gate approval. **Open:** the five round-limited cases, #34, #36, and an independent precompile implementation.
