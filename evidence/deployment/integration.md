# Creation joined with typed transactions and native precompiles (#34)

**Question.** Do #34's creation and lifecycle code, #35's native precompiles and #36's typed transactions work together without losing a case?

**Answer.** Yes on the frozen Osaka corpus. **14,659 of 14,664** pass with the native bridge. The other 5 are `unsupported` at the bridge's round limit. No case failed, crashed or went missing, and none regressed. The 20-case sample stays 20/20. This is not Osaka parity or a G2 approval.

**Inputs.** #34 `d489b0c73d99a08ba6dad71651d107870acaba5b`, #36 candidate `765a896421a89039b9bfafc891901a7d33bb9afe` (contains #35), merged as `1bebe57934ec4b7e65210182659d7cd2aa770414`. #36 was not yet reviewed or merged upstream. Earlier reports are unchanged.

## Results

| Run | Pass | Unsupported | Fail, crash or missing | Exit |
|---|---:|---:|---:|---:|
| #36 with the bridge, before | 11,266 | 3,398 | 0 | |
| **Joined, with the bridge** | **14,659** | **5** | **0** | 0 |
| #34 without the bridge, before | 9,761 | 4,903 | 0 | 1 |
| Joined, without the bridge | 11,160 | 3,504 | 0 | 1 |

Accepted cases: 13,844 of 13,849. Invalid cases: 815 of 815. By stable key, every pass in #36 (bridge and plain) and in merged #34 still passes. The bridge script's exit 0 means no regression, not that every case passed.

**Still unsupported with the bridge,** all `precompile rounds`, as in #36: `test_ecrecover_short_buff`, and four `discount_table_1_of_4` G1MSM cases (invalid gas, two invalid lengths, valid gas). A case may use 64 engine runs. The limit was kept.
**Without the bridge:** calls that stop at `CALL` 2,782, `CALLCODE` 313, `STATICCALL` 218, `DELEGATECALL` 170, and 21 precompile targets.

## Reconciled behaviour

- Init code, at the root and nested, reaches the native backend. A pending request undoes the creation, and the rerun starts clean.
- The creation cost and the init code limit apply to any type with an empty target, as in EELS `transactions.py`. Types 3 and 4 are still refused as creations, now after those gas checks.
- Creation keeps EIP-7702 senders. #34's `delegated sender` stop is gone because #36 runs them.
- Order after execution: refund cap and floor, fees, deletion of destroyed accounts, then the EIP-161 pass.

**Changed tests.** Two #36 fault-order tests used 21,000 gas with an empty target. They now start at 53,000, so the later faults are still reached. `test_state_exec` drops the creation refusal. A new Blood test deploys a precompile's answer as code. Its first version failed because its sender was too poor, not because of the engine.

## Checks

| Check | Result |
|---|---|
| `blood check`, `blood lint`; `blood test` on VM, native dev, native release | Clean; 323/323 each |
| `tools/ci/verify.sh` with native binaries, bridge and REVM | 250 run, 242 passed, 8 skipped. Kit 10/10 |
| Strict [replay.sh](replay.sh): 14 tests, the deployment case and 3 controls | Pass |
| Backend with flipped output bits, `eip196_ec_add_mul` | 120 of 176 fail, exit 1 |
| Frame smoke against REVM; trie and baseline; `transaction_test` | 235/235; 22/22; 94/94 |

Skips: 4 bench binaries, 2 private S05 pairs, 1 `DVP_RUNNER`, 1 pinned trie (run separately). `verify.sh` ran before the new Blood test was corrected and this report was written. The rebuilt `bevm-tx` had the same hash. `tools/blood/check.sh` was not run because it downloads. The backend's Cargo tests were not rerun.

## Replay
```sh
. ~/sprint/env; S=~/sprint; d=$(dirname "$BEVM_FRAME"); framebuild
for x in bevm_tx:bevm-tx eth_tx:tx eth_trie:eth-trie hosted:bevm-hosted; do blood build ${x%:*}.cli.main --release -o $d/${x#*:}; done
export TX=$d/tx BEVM_TX=$d/bevm-tx TRIE=$d/eth-trie NATIVE_PRECOMPILE=$S/pc-target/release/native-precompile
BASE=$S/join36/full.jsonl bash evidence/precompiles/run.sh NEW_DIR      # 44 s, exit 0
bash evidence/osaka-execution/run.sh NEW_PLAIN                          # no bridge, exit 1
python3 -B evidence/precompiles/score_diff.py $S/merged34/full.jsonl NEW_DIR/full.jsonl
bash evidence/deployment/replay.sh NEW_REPLAY
export TX_DECODE=$TX ETH_TRIE=$TRIE BEVM_HOSTED=$d/bevm-hosted STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka ROOT_PYTHON=$S/stateenv/bin/python TX_PYTHON=$S/txenv/bin/python
bash tools/ci/verify.sh; blood check; blood lint; blood test --engine vm; blood test --engine native; blood test --engine native --release
```
The spoiled backend is built as in the [precompile report](../precompiles/report.md), with KIND `output`.

## Environment and limits

- **SHA-256:** `bevm-tx` `8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618`, `native-precompile` `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153` (prebuilt), `full.jsonl` `d47e8f4538bb1c4bff7ee9e98ee07b721e556162179d2d2ccfb96fca37b4a621`, `full.json` `5cd3767e3e757918766ddb4db51f73f30501046176883f111ce8f1ebbc89e064`. Toolchain, flags and machine are those of the [#34 report](report.md).
- Precompile arithmetic comes from REVM's library, so agreement with REVM says nothing about it. The EELS fixtures are the independent check. Replaying a case for each answer is a test design, not a production one.
- With incomplete prestate, unlisted storage on a balance-only account is not seen as a collision. Sender recovery is Python. One x86-64 machine. CI has no corpus or native binaries.
- **Logs:** `/tmp/evidence34j.tgz`, SHA-256 `3bdfa60f5a4e758c24d4d9bd7840fb304e38aae7e20c162a99c0f73360094467`, for the host to keep as `runs/evm-sprint/evidence34j.tgz`. Not yet confirmed.
- **Spend:** about 7 minutes of integration wall from 03:21:43 UTC. Cost and tokens are unavailable. **Pending:** #36 review and merge, reviews of this join, host PR and CI, and G2.
