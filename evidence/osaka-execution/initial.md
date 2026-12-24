# Initial full Osaka execution with Blood (#30)

**Tested engine commit:** `d06cf4ecb61ca8fafd8f15e4ba11209764c978d4`. This result holds for that commit only. The commit adding this file changes no engine code.

**Answer.** Blood passes **6,538 of 14,664** (44.6%). 8,121 are `unsupported`, 5 fail, exit 1. There are **no gas, status, log, post-state or root mismatches**, crashes, timeouts or batch faults. That covers only the 6,079 accepted cases Blood executed. It says nothing about the unsupported ones, and is not Osaka parity.

| Fixture expects | Cases | Pass | Unsupported | Fail |
|---|---:|---:|---:|---:|
| Accepted | 13,849 | 6,079 | 7,770 | 0 |
| Invalid | 815 | 459 | 351 | 5 |

## Failures, for reduction

All 5 are `wrong-exception`. The bytes are type 4 with an empty authorization list plus a second fault. The decoder (`core/eth_tx/decode.blood:334`) returns `TYPE_4_EMPTY_AUTHORIZATION_LIST`, but EELS accepts only the other reason. All are refused, so no state is affected.

| Expected | Case | Test |
|---|---|---|
| `INVALID_SIGNATURE_VRS` | `7ec284a60ea3e819`, `a9d5525da85343ca`, `d807640e2791f0dd`, `fcf2619fbec29aac` | `frontier/validation` `test_bad_v_r_s` |
| `INVALID_CHAINID` | `ef320bbfdb62205b` | `london/eip1559_fee_market_change` `test_invalid_chain_id` |

Manifest keys are in `full.jsonl`.

## Unsupported, by first reason reported

Fixing one reason may expose another, so these counts are not predicted gains.

| Reason | Cases | Largest families |
|---|---:|---|
| `CALL` `0xf1` | 2,583 | BLS 968, P256 387, pairing 191, EC add/mul 168, modexp gas 158 |
| Contract creation | 2,150 | EIP-2200 774, stSStoreTest 456, stStackTests 211 |
| Transaction type 4 | 796 | EIP-7702 687, EIP-7623 93 |
| Transaction type 3 | 699 | EIP-4844 597, EIP-7623 87 |
| `CREATE` `0xf0` | 494 | stCreateTest 90, EIP-6780 50 |
| `CREATE2` `0xf5` | 372 | stCreate2 96 |
| `CALLCODE` `0xf2` | 303 | stPreCompiledContracts 103, frontier/precompiles 53 |
| `SELFDESTRUCT` `0xff` | 284 | stCallCodes 90, stStaticCall 50 |
| `STATICCALL` `0xfa` | 211 | frontier/precompiles 53, stPreCompiledContracts 51 |
| `DELEGATECALL` `0xf4` | 166 | frontier/precompiles 53, stPreCompiledContracts 51 |
| `currentExcessBlobGas` not zero | 27 | EIP-4844 27 |
| Precompile as transaction target | 21 | EIP-4844 6, stPreCompiledContracts2 6 |
| Delegated sender | 15 | EIP-7702 15 |

The four call opcodes (3,263) are implemented. They still stop for a precompile, a delegated or unlisted target, or a memory limit. The families point mainly to precompiles, but the reply names only the opcode, so the split was not measured.

| Fork directory | Pass / cases | Fork directory | Pass / cases |
|---|---:|---|---:|
| frontier | 668 / 1,090 | london | 5 / 6 |
| homestead | 1 / 9 | shanghai | 26 / 82 |
| byzantium | 55 / 602 | cancun | 232 / 1,252 |
| spurious_dragon | 3 / 87 | prague | 214 / 2,254 |
| constantinople | 51 / 114 | osaka | 620 / 1,231 |
| istanbul | 3 / 852 | mpt | 55 / 55 |
| berlin | 564 / 581 | ported_static | 4,041 / 6,449 |

## Known fault this corpus does not show

At this commit `CALL` and `STATICCALL` leave a touched empty account in state (EIP-161), so the root is wrong. A separate probe found it (plan30). Here all 84 `spurious_dragon/eip161_state_trie_clearing` cases are unsupported, so **zero root mismatches does not clear it**. Another lane owns the fix. Rerun after it lands.

## Checks

- Second full run: `full.jsonl` byte-identical.
- Controls on stExample (36 cases), one case spoiled: `gas`, `post` and `logs` each scored 35/36, exit 1, classes `gas-used`, `state-root`, `logs`.
- `blood test`: 225/225 on VM and on native release. Signed, driver and scorer tests: 29/29.
- `verify.sh` and native debug tests were not run here.

## Replay

Environment as in the [corpus report](../osaka-corpus/report.md). No reason table is used. 4 jobs, 39 s.

```sh
blood build eth_tx.cli.main --release -o $d/tx
blood build bevm_tx.cli.main --release -o $d/bevm-tx
blood build eth_trie.cli.main --release -o $d/eth-trie
TX=$d/tx BEVM_TX=$d/bevm-tx TRIE=$d/eth-trie bash evidence/osaka-execution/run.sh NEW_DIR
```

| SHA-256 | |
|---|---|
| `bevm-tx` | `d0a96f572e187c4719f5cb5df811c0b18a6d8f5fb64ee930bea859475f65c1bb`, same as plan30 |
| `tx` | `0d2d490dd9dd3ff80b04254fd441975d72a23549a5139140571a599a46fbc5d1`, differs from plan30, cause unknown |
| `eth-trie` | `81c675b4709ec437e13de76974bed4264d542be3b9822a646f10a5d1f051fc39`, differs from plan30, cause unknown |
| `full.jsonl` | `4eb0b2d4f32b1b2ec6685b2382687da4ef70add96682a5484bb42c4b82339486` |
| `full.json` | `5fa4207e09f5c53e10ad3e5dcaba0fe38fd0af3a7d7b9a9c24a56f2cb8d6b288` |

Results are in `~/sprint/full30/`, outside Git. Corpus digests were checked against the pinned [summary](../osaka-corpus/summary.json).

Signature recovery is Python, not Blood. Blood roots were computed and compared with Python roots on accepted replies.
