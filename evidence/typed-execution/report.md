# Blob and set-code transactions on Osaka (#36)

**Question.** Does Blood run signed type 3 and type 4 transactions like the EELS fixtures and pinned REVM, without losing a result from [#30](../osaka-execution/report.md)?

**Answer.** Yes, for what it runs. Blood now passes **7,878 of 14,664** (53.7%), up from 6,543. The other **6,786 are `unsupported`**. None failed, crashed or went missing, and the run exits 1. This is not Osaka parity, and it approves nothing.

## Results

| Type | Cases | #30 pass | Pass | Unsupported | Fail |
|---|---:|---:|---:|---:|---:|
| 0 | 11,520 | 5,526 | 5,550 | 5,970 | 0 |
| 1 | 724 | 584 | 589 | 135 | 0 |
| 2 | 905 | 413 | 414 | 491 | 0 |
| 3 | 712 | 13 | 710 | 2 | 0 |
| 4 | 803 | 7 | 615 | 188 | 0 |
| **All** | **14,664** | **6,543** | **7,878** | **6,786** | **0** |

- **Against #30, by stable key:** same 14,664 keys. 6,543 stayed pass, 1,335 went from unsupported to pass, 6,786 stayed unsupported. No other change.
- **By expectation:** accepted 7,159 of 13,849, invalid 719 of 815. A pass needs status, gas, logs, post-state, log hash and state root to match, or the expected reason.
- **REVM, complete replies:** [compare.py](compare.py) selected all 1,515 type 3 and 4 cases and 30 other newly passing ones. 1,080 accepted replies are equal, including output. 275 refusals agree on status only, because REVM words reasons differently. 190 are unsupported. Differences: 0.
- **#21 sample:** 19 of 20 pass, 1 unsupported (creation), exit 1, as in #30.
- **Still unsupported, by first reason:** `CALL` 2,730, contract creation 2,150, `CREATE` 517, `CREATE2` 383, `CALLCODE` 309, `SELFDESTRUCT` 292, `STATICCALL` 217, `DELEGATECALL` 167, precompile target 21. Fixing one may expose another.

## Issue criteria

| Criterion | Result |
|---|---|
| Blob gas and fee | Price from excess blob gas in exact integers. The charge is debited up front and burnt. An overflow is unsupported |
| Blob hashes, limits, type 3 rules | `BLOBHASH`, 6 per transaction, 9 per block, version byte, fee cap, funds, no creation |
| Authorisations | Chain, nonce, code and signer checks. Skipped tuples still cost 25,000. The pinned Python library recovers the signer |
| Delegation | One hop for the root call and all four call opcodes. The access charge applies to nested calls only |
| Nonce, refund, revert | A halted call keeps delegations, nonces and the 12,500 refund (Blood test). The cap and floor apply afterwards |
| Against EELS | `eoa_delegation.py` and `fork.py` were read, not run. No divergence found in the checks, warming, refund or persistence |

**Reason precedence.** The engine follows EELS: gas and floor, 2^24 cap, nonce maximum, priority fee, block gas, block blob gas, base fee, blob count, blob version, blob fee cap, creation, empty list, nonce, funds, sender code. Mixed-fault Blood tests pin this. The decoder refuses zero blobs, bad blob versions and type 3 or 4 creation before the engine sees them, so a transaction with several faults may get another name than in EELS. No corpus case shows this.

## Red and green
| Control | Red | Green |
|---|---|---|
| `test_typed_execution` on the #30 engine | 18 failures in 9 tests | 9/9 |
| Merged tree before the last fix | Blood VM 255/256: a test still refused nonzero excess blob gas | 256/256 |
| Engine without the blob debit | 1 failure, the blob payment test | 9/9 |
| Engine without the tuple nonce check | 1 failure, `wrong nonce` | 9/9 |
| Spoiled gas, post-state or log in one type 3 and one type 4 case | Exactly 1 failure each, 6 of 6 runs | 632/814 and 533/758 pass, 0 fail |

**Changed expectations.** These tests expected `unsupported` for what #36 now runs:
- `tx_wire_tests`: nonzero `currentExcessBlobGas` now parses. Two refusals were added: over 64 bits, and a price too large.
- `tx_validate_tests`: type 3 is no longer an unsupported type. A malformed `ef0100aa` sender is now `SENDER_NOT_EOA`, and such a target is ordinary code. Neither is a delegation, which needs 23 bytes.
- `call_gas_tests` and `calls_examples_tests`: a call to delegated code now pays for the delegate and runs it. Missing accounts are still refused.
- `test_state_exec` and `test_state_blood`: signed type 3 and 4 transactions now reach the engine and get EVM results.

## Checks on the merged code

| Check | Result |
|---|---|
| `tools/ci/verify.sh` with native binaries | 234 run, 225 passed, 9 skipped. Kit 10/10 |
| `tools/ci/verify.sh` with a bare environment, as in CI | 234 run, 163 passed, 71 skipped. Kit 10/10 |
| `blood check`, `blood lint`; `blood test` on VM, native release and native dev | Clean; 256/256 each |
| Typed, driver, execution, gate, touch and rejection tests | 38/38, none skipped |
| Frozen `transaction_test`; smoke against REVM; trie and baseline; hosted | 94/94; 235/235; 22/22; 1/1 |

The 9 skips: 4 need bench binaries, 2 private S05 pairs, 1 `DVP_RUNNER`, 1 the trie environment, 1 `BEVM_HOSTED`. The last two were run separately. `tools/blood/check.sh` was not run because it downloads.

## Inputs and environment

- **Merged code** `8ba3240`. Base `86d9a4e`, blob `1f0cd8d210009bf38ca929b3c42b684bdb0fc47c`, setcode `1f0783530c7f1e063984c1e13cb1984339dc6a29`, inputs `f542175b6934124a6c5d2533d521f3155db3ceb1`. No textual conflicts. One duplicate delegation check was removed.
- **References:** EELS source `391d8a05d5cb182542ac7e7330c858b6ee03f990`, REVM v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`, corpus as in [#29](../osaka-corpus/report.md).
- **SHA-256:** `bevm-tx` `43fa28b99cb0c4b65cbd4f8f11d3127fda0c5f0aafc684ce4821459c3753cc1c`, `state-reference` `b3d64ea32a9a9e8c490fdd3fa47f1c3e8ddf5261ce9b785188584bf04885fc16`, `full.jsonl` `6774480e72f71b49d8069e00d64fa44dd31416543245a3be06f5997ae5c5b9ae`, `compare.json` `c90946eaa0e0beb7f4e4a29d2fd6d5468c4de4fec38b3a5b7383491af63f663c`.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang and LLVM 18.1.3-1ubuntu1 for `x86_64-pc-linux-gnu`, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8. `BLOOD_LIBLLVM` names libLLVM 20.1.2. Flags: `blood build --release`, `BLOOD_CPU` unset. The Clang and link lines were not traced.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64 AMD EPYC, 8 CPUs, Python 3.12.3. **Logs:** `runs/evm-sprint/evidence36.tgz` on the host. Its hash is in the hand-off.

## Replay
`~/sprint/commands36` does the builds, typed tests, corpus and comparison in about 50 s. A fresh clone gave an identical `full.jsonl`.
```sh
. ~/sprint/env; bash ~/sprint/commands36 NEW_DIR; framebuild; S=~/sprint
export TX_DECODE=$d/eth-tx BEVM_TX=$d/bevm-tx ETH_TRIE=$d/eth-trie STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native --release; blood test --engine native
$TX_PYTHON -B adapters/tx/oracle.py score --results NEW.jsonl -- $TX_DECODE; python3 -B adapters/smoke.py $BEVM_FRAME $REVM_FRAME NEW_DIR2
```

## Limitations and gaps
- Types 3 and 4 with creation, calls to precompiles or `SELFDESTRUCT` inside stay unsupported. So do the type 3 network wrapper, blob data and KZG proofs, and a delegate missing from the prestate.
- Blob totals over several transactions and excess blob gas from a parent header are out of scope. The blob schedule is Osaka's without a blob-parameter fork.
- Sender and authority recovery are Python, not Blood. Type 3 and 4 creation is refused without its creation gas and initcode checks (#34).
- `eth-tx` and `eth-trie` are byte-identical within one checkout but not between checkouts. `bevm-tx` matched. One x86-64 machine. CI has no corpus, REVM or native binaries.

**Spend.** Issue wall from 02:59:30 UTC: about 17 minutes. Aggregate worker effort: about 21 minutes, estimated. Cost and tokens are unavailable. **Approvals pending:** separate Boat review, host PR and CI, and gate approval with its named owner.
