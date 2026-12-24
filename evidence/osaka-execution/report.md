# Signed calls and the full Osaka profile (#30)

**Question.** Do signed Blood transactions with nested calls match the EELS fixtures and pinned REVM, and how much of the frozen Osaka `state_test` profile runs?

**Answer.** Blood passes **6,543 of 14,664** (44.6%). The other **8,121 are `unsupported`**. None failed or went missing, and the run exits 1. No known root mismatch remains in what executes. This is not Osaka parity.

**G2.** This is engineering evidence towards G2 only. It is **not a G2 approval**, and the unsupported 55.4% is open work.

## Results
| Fixture expects | Cases | Pass | Unsupported | Fail, crash or missing |
|---|---:|---:|---:|---:|
| Accepted | 13,849 | 6,079 | 7,770 | 0 |
| Invalid | 815 | 464 | 351 | 0 |
| **All** | **14,664** | **6,543** | **8,121** | **0** |

A pass needs matching status, gas, logs, post-state, log hash and state root. Python and Blood compute both commitments. An invalid case needs the expected reason. No case is excluded and no reason table is used. A second run gave an identical `full.jsonl`.

**Comparison.** On the same corpus #29 scored REVM at 14,661, with 1 unsupported and 2 `unclassified-rejection`, using reason tables. Blood at `d06cf4e` ([first run](initial.md)) scored 6,538, with 8,121 unsupported and 5 `wrong-exception`. Only those five rows changed.

**Unsupported, by first reason reported.** Fixing one may expose another. `CALL` 2,583, in families that point mainly to precompiles. Contract creation 2,150. Type 4 transactions 796, type 3 699. `CREATE` 494, `CREATE2` 372. `CALLCODE` 303, `SELFDESTRUCT` 284, `STATICCALL` 211, `DELEGATECALL` 166. Nonzero `currentExcessBlobGas` 27, precompile as target 21, delegated sender 15.

## Issue criteria
| Criterion | Result |
|---|---|
| Published signed transfer | EELS case `61bbdcf9c3ff51fd` (`test_non_zero_value_transaction_call`), details below |
| Synthetic signed transfer | Toy-key vector `dynamic fee`: hand-worked state, gas 21,000 and recovered sender match, and REVM agrees |
| Invalid nonce | Low and high are refused with no post-state. Neighbouring cases are unaffected |
| Prague/Osaka CLZ | Prague rejects it, Osaka runs it, and REVM agrees. The corpus CLZ group passes 594 of 598, 4 unsupported |
| Reverting child | Balances, storage, logs and refund are undone, also for a grandchild. REVM agrees |
| #21 sample | 20 scored: 19 pass, 1 unsupported (creation, `032a04587b0b16cf`), exit 1. It was 16 and 4 |
| Host and decoding faults | Fail closed: driver tests pass and spoiled replies are caught |

**Published transfer, expected and observed equal:** success, gas 21,000, no logs. Sender `0xd719…5f6f` nonce 0 to 1, balance `0xe8d4a51000` to `0xe8d4a1dbaf`. Recipient `0xb94f…bf0b` gets 1, beneficiary `0x2adc…f9ba` `0xf618`. State root `0xff347d6e5e6fd3895dc81ae59d36e369213195e7a4dde7f7404ec7399d065cd1`. The gate and touch tests otherwise use synthetic vectors.
## Faults fixed, red then green

| Fault | Red | Merged |
|---|---|---|
| Signed calls unsupported | `test_execution_gate`: 4 of 6 fail | 6/6 |
| A nested `CALL` or `STATICCALL` left a touched empty account, so the root was wrong (EIP-161) | `test_touch` on `d06cf4e`: 3 of 7 fail | 7/7, roots included |
| Type 4 empty list reported before a bad chain ID or signature | 5 corpus cases, and `test_rejection_order`: 1 of 2 fails | 5/5, 2/2 |

**Controls.** An engine without rollback fails both revert tests. Changed gas, balance and logs each score 35 of 36 on stExample, exit 1, with classes `gas-used`, `state-root` and `logs`. **Changed expectation:** one existing Blood test counted 2 journal entries. It now expects 3, because the touch is recorded.

## Checks on the merged tree

| Check | Result |
|---|---|
| `tools/ci/verify.sh` with native binaries | 224 run, 215 passed, 9 skipped. Kit 10/10 |
| `blood check`, `blood lint`; `blood test` on VM, native release and dev | Clean; 229/229 each |
| Signed, driver, decoder and frame tests | 62/62, none skipped |
| Frozen `transaction_test` | 94/94 |
| Smoke and frames against REVM; trie and baseline in `stateenv`; hosted harness | 235/235, 8/8; 22/22; 1/1 |

Skips: 4 need bench binaries, 2 private S05 pairs, 1 `DVP_RUNNER`. The pinned trie and hosted skips were run separately. `tools/blood/check.sh` was not run because it downloads. Its three commands passed with the local toolchain, but not from a cold store.

## Inputs and environment

- **Merged code** `7b09368e659a4cc1d98cf424b4c85dee8a31d9ed`, from `d06cf4e`, gate `722c749`, score `3438484`, touch `508d9f8`, errors `7804961`. No conflicts.
- **References:** EELS `tests@v21.0.3`, source `391d8a05d5cb182542ac7e7330c858b6ee03f990`. REVM v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`. Corpus digests are those of [#29](../osaka-corpus/report.md).
- **SHA-256:** `bevm-tx` `29a7f56a6e799385dbbed0bd702c38108435319e86c56321b0f9cf0f9793c198`, `tx` `7a8be5a2488f912d28d1e1460499c98e4b8869808389d2ecc50f67c9fba5b4c9`, `eth-trie` `7cb500654bb133cdd5ffbf75367bda059addd41b374776afd412cabae8904709`, `state-reference` `b3d64ea32a9a9e8c490fdd3fa47f1c3e8ddf5261ce9b785188584bf04885fc16`, `full.jsonl` `391657f110f0820e2c5f83588d799f6788d311be9e36cb9d17fa15a79e0dd99c`, `full.json` `cac5a875b80bb8a0939f0f2b4acaf765b979a19f4ef7c08c6941b914feec7e11`.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang and LLVM 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8. `BLOOD_LIBLLVM` names 20.1.2. **Flags:** `blood build --release`, `BLOOD_CPU` unset. #29 traced the Clang and link flags, not traced again here.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64 AMD EPYC, 8 CPUs, Python 3.12.3. **Logs:** `runs/evm-sprint/evidence30.tgz` on the host, SHA-256 `13fe56389c30549179f05bd02e74c4fa80e66db652e91e307c6f7f9d96fc6a52`. The host verified and retained it, extracted both full results and confirmed only five changes, all from fail to pass. It holds both runs' rows, lane logs and controls, without binaries or inputs.

## Replay
From the root, `~/sprint/env` sets the offline toolchain and `$d`. The [corpus report](../osaka-corpus/report.md) builds `$S/corpus29`, `$S/osaka` and `state-reference`.
```sh
. ~/sprint/env; S=~/sprint; framebuild
for x in bevm_tx:bevm-tx eth_tx:tx eth_trie:eth-trie; do blood build ${x%:*}.cli.main --release -o $d/${x#*:}; done
export TX_DECODE=$d/tx BEVM_TX=$d/bevm-tx ETH_TRIE=$d/eth-trie STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
TX=$TX_DECODE TRIE=$ETH_TRIE bash evidence/osaka-execution/run.sh NEW_DIR   # 33 s, exit 1
python3 -B -m unittest tests.test_execution_gate tests.test_touch tests.test_rejection_order
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native --release
$TX_PYTHON -B adapters/tx/oracle.py score --results NEW.jsonl -- $TX_DECODE
# Red: the unittest line with BEVM_TX or TX_DECODE built from d06cf4e. Spoiled reply (KIND gas, post or logs):
python3 -B adapters/state/corpus_score.py $S/corpus29 --group ported_static/stExample --engine "python3 -B adapters/state/corpus_fault.py KIND e7ba0ec5028e2b56 $TX_PYTHON -B adapters/state/blood.py --decoder $TX_DECODE --engine $BEVM_TX" --roots "$ROOT_PYTHON -B adapters/state/roots.py" --check-roots $ETH_TRIE --out NEW.jsonl --summary NEW.json
```

## Limitations and gaps
- **EIP-161 rests on REVM and the EIP.** The pinned EELS files show no touch tracking, so EELS may keep such accounts. All 84 corpus cases for it are unsupported. Value and insufficient-balance calls to empty accounts have native tests only.
- Sender recovery is Python, not Blood. Fixtures publish no return data, so only the signed tests compare output with REVM.
- Rejection order still differs from EELS for legacy range checks against chain ID. `oracle.py` alone reports an empty list when a signature is in range but unrecoverable. The driver does not. One x86-64 machine. Block-level behaviour is out of scope. CI has no corpus, REVM or native binaries.

**Spend.** Issue wall from 02:41:30 UTC: about 14 minutes. Aggregate worker effort is estimated at 20 minutes. Cost and tokens are unavailable. **Approvals pending:** separate Boat review, host PR and CI, and G2 with its named owner.
