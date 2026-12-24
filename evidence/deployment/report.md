# Contract creation and account lifecycle (#34)

**Question.** Do creation transactions, `CREATE`, `CREATE2` and `SELFDESTRUCT` in Blood match the EELS fixtures and pinned REVM, and does the 20-case sample clear?

**Answer.** Yes for what executes. The sample passes **20 of 20** (19 in #30). The frozen Osaka profile passes **9,761 of 14,664** (66.6%), up from 6,543. The other **4,903 are `unsupported`**, so the run exits 1. None failed, crashed or went missing, and no earlier pass was lost. This is not Osaka parity and not a G2 approval.

## Results
| Fixture expects | Cases | Pass | Unsupported | Fail, crash or missing |
|---|---:|---:|---:|---:|
| Accepted | 13,849 | 9,201 | 4,648 | 0 |
| Invalid | 815 | 560 | 255 | 0 |
| **All** | **14,664** | **9,761** | **4,903** | **0** |

A pass needs matching status, gas, logs, post-state, log hash and state root, with both commitments computed in Python and Blood. No case is excluded and no reason table is used. A second run gave an identical `full.jsonl`.

**Against #30, by stable key.** The key sets are equal. 6,543 pass in both, 3,218 went from unsupported to pass, 4,903 stay unsupported, 0 regressed.

| First stop in #30 | Cases | Pass now | Still unsupported |
|---|---:|---:|---:|
| Contract creation | 2,150 | 2,115 | 35: 17 delegated sender, 18 call opcodes |
| `CREATE` | 494 | 471 | 23: call opcodes |
| `CREATE2` | 372 | 348 | 24: call opcodes |
| `SELFDESTRUCT` | 284 | 284 | 0 |

**Unsupported now, by first reason.** `CALL` 2,635, `CALLCODE` 307, `STATICCALL` 212, `DELEGATECALL` 174. Type 4 transactions 796, type 3 699. Delegated sender 32, nonzero `currentExcessBlobGas` 27, precompile as target 21. Call stops can be precompiles, delegated code, missing prestate or an engine limit. They were not split here. #35 and #36 are not merged.

## Issue criteria

| Criterion | Result |
|---|---|
| Official signed deployment | EELS case `032a04587b0b16cf` (`test_create_contract_sstore_during_init`): success, gas 75,176, account `0x8d4d1200ab32c7b983fc2add380de575db3cda41` with nonce 1 and slot 0 = `0xff`, state root `0x84178ce43834c64d346c6ddb581633f8e4ebb56cfc315c56d4d65f7bfe2c5f07` |
| Address derivation | Hand vectors in `create_tests.blood`. The signed address comes from the separate `rlp` and `eth_hash` packages |
| Gas, init code and code limits | Signed cases at the limits, worked by hand. EIP-3860 corpus group 56/56 |
| Collision, nonce, value | Nonce or code collides, a balance alone does not. A collision spends all gas |
| Runtime validation and deposit | `0xef` prefix, 24,577 bytes and one gas too little all fail and roll back |
| Child rollback | `create_ops_tests.blood`. `stCreateTest` 153/153, `eip1014_create2` 26/26 |
| Created in this transaction, `SELFDESTRUCT` | EIP-6780 group 212/212. Two signed cases destroy an account in its own init code, at the root and in a child |
| Unsupported boundaries | Kept for precompiles, delegation, types 3 and 4, and missing prestate |

## Integration
Lanes merged in order: create `1b02540`, lifecycle `d8d32a6`, nested `7773d51`, on base `524db92`. Two conflicts:
- `tx_transition.blood`: destroyed accounts are deleted after the fees, then the EIP-161 pass runs. That pass does not add a created address.
- `calls_examples_tests.blood`: each lane had removed the opcodes it implemented. Only `BLOCKHASH` of an unknown hash was left.

**Changed expectations,** all because the feature now runs: three Blood tests use `BLOCKHASH` as the unsupported opcode, `test_execution_gate` expects no gap, and `test_state_exec` expects the legacy creation to be accepted. No oracle value, historical report or `parity/` file changed. The merge added the two signed destruction cases and updated the [host API](../../docs/host-api.md).

**Red and green.** With #30's `bevm-tx` (`29a7f56a…`), `test_deployment` and `test_execution_gate` give 8 errors and 1 failure of 14. Merged, 14/14.
**Controls.** Changed gas, balance and logs on the deployment case each score 0/1, exit 1, as `gas-used`, `state-root` and `logs`. A first attempt filtered out the target case, spoiled nothing and was discarded.

## Checks on the merged tree
| Check | Result |
|---|---|
| `blood check`, `blood lint`; `blood test` on VM, native dev and native release | Clean; 268/268 each |
| `tools/ci/verify.sh` with native binaries, at `5f93ec1` | 230 run, 221 passed, 9 skipped. Kit 10/10 |
| `verify.sh` again with the final tests and this report, no binaries set (as in CI) | 232 run, 182 passed, 50 skipped. Kit 10/10 |
| Signed deployment, gate, touch, order and state tests, with REVM | 29/29 |
| Frame smoke and frame tests against REVM; `transaction_test` | 235/235, 17/17; 94/94 |
| Trie and baseline in `stateenv`; hosted harness | 22/22; 1/1 |

Skips: 4 need bench binaries, 2 private S05 pairs, 1 `DVP_RUNNER`, and the pinned trie and hosted skips ran separately. `tools/blood/check.sh` was not run because it downloads.

## Inputs and environment

- **Code** `30f3545` (Blood sources as in `5f93ec1c28929698a70c40eb032b1151dc96eabb`). **EELS** `391d8a05d5cb182542ac7e7330c858b6ee03f990`, `tests@v21.0.3`. **REVM** v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`. On this corpus [#29](../osaka-corpus/report.md) scored REVM at 14,661. It was not rerun here.
- **SHA-256:** `bevm-tx` `e6c804e95ec979b56884529d3330bb7564d635864362bff4b91aa5459078e33a`, `state-reference` `b3d64ea32a9a9e8c490fdd3fa47f1c3e8ddf5261ce9b785188584bf04885fc16`, `full.jsonl` `9ad2840ea31cebdf468f233dbb5a2968014d2a15caea3de5d0234b1bbbb36427`, `full.json` `e31b931cac68433dcea663a7b6065ec97647203a1c38aa19bc709ba7df3e7d47`. A fresh clone reproduced `bevm-tx`. Its `tx` and `eth-trie` had other hashes than the cached builds; the cause was not investigated.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang and LLVM 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8, `BLOOD_LIBLLVM` libLLVM 20.1.2. **Flags:** `blood build --release`, `BLOOD_CPU` unset, offline, verdict cache off. The linker target was not traced.
- **Host:** Ubuntu 24.04, Linux 7.0.0-44-generic, x86-64, 8 CPUs, Python 3.12.3.
- **Logs:** `runs/evm-sprint/evidence34.tgz` on the host, SHA-256 `fed0b8729a2ebc619b5741b424d637f42443c9720dddda06a756adec9654bef0`. The host verified and retained it.

## Replay
The targeted checks are in [replay.sh](replay.sh).
```sh
. ~/sprint/env; bash evidence/deployment/replay.sh NEW_DIR   # targeted: builds, 14 tests, deployment case, 3 controls; 28 s in a fresh clone
b=NEW_DIR/bin; TX=$b/tx BEVM_TX=$b/bevm-tx TRIE=$b/eth-trie bash evidence/osaka-execution/run.sh NEW_FULL   # 44 s, exit 1
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native; blood test --engine native --release
```

## Limitations and gaps
- With incomplete prestate, unlisted storage on an account with only a balance is not seen as a collision. A missing created account is `unsupported`.
- Of the EIP-161 corpus group, 82 of 84 cases are still unsupported. Fixtures publish no return data, so only the signed tests compare output with REVM.
- Sender recovery is Python. One x86-64 machine. CI has no corpus, REVM or native binaries, so it skips the signed tests.

**Spend.** Issue wall about 15 minutes from 02:59:30 UTC. Aggregate worker effort is estimated at 20 minutes. Cost and tokens are unavailable. **Approvals pending:** separate Boat review, host PR and CI, and G2 with its named owner.
