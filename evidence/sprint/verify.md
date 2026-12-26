# Independent replay of the joined engine (#38)

**Question.** Does one unmodified checkout, built from empty output, pass every frozen Osaka case with the native precompile backend?

**Answer.** Yes, locally: **14,664 of 14,664** `state_test` cases at `dd07c3062c6d0cbd7dee5a9f06a1ed2c1d58faf8`. This is a result on one frozen selection. It is not Ethereum parity, a release claim or an approval.

## Results
| Check | Pass | Fail, error, crash, timeout | Unsupported | Missing |
|---|---:|---:|---:|---:|
| Accepted cases | 13,849 / 13,849 | 0 | 0 | 0 |
| Invalid cases | 815 / 815 | 0 | 0 | 0 |
| Signed transactions (`transaction_test`) | 94 / 94 | 0 | 0 | 0 |
| #21 sample, original harness | 20 / 20 | 0 | 0 | 0 |
| Smoke frames, Blood and prebuilt REVM | 235 / 235 each, all steps agree | 0 | 0 | 0 |

**Omissions: none.** The backend answered 4,266 requests across all 18 addresses.

**Against prior main** (#34 at `934ba12`, rows `d47e8f45…b4a621` from the [#34 join](../deployment/integration.md)): 14,659 pass → pass, 5 unsupported → pass, no other change. The five are `test_ecrecover_short_buff` and, for `discount_table_1_of_4`, `test_invalid_gas_g1msm`, `test_invalid_length_g1msm` (one byte too long, one too short) and `test_valid_gas_g1msm`. #42 raised the replay limit they hit.

**Against pinned REVM.** REVM was not rerun on the corpus. Its [committed record](../osaka-corpus/summary.json) is 14,661 of 14,664. Blood passes the other three. They are limits of the REVM adapter or its reason table, not shown to be REVM execution faults:

| Case | REVM record |
|---|---|
| `test_create_blobhash_tx`, `test_contract_create` | Rejected, but `unexpected length` is too generic to match the EELS reason |
| `test_high_gas_price_paris` | `unsupported`: the adapter cannot represent the value |

## What the check refuses
[replay.sh](replay.sh) exits nonzero unless there are exactly 14,664 unique rows, with the manifest's IDs and keys, only pass fields, 13,849 accepted and 815 invalid, no batch fault, the pinned corpus digests, a matching results digest and requests to all 18 precompile addresses. It does not rely on `score_diff.py`, which accepts cases that stay unsupported.

It holds Amsterdam's 16,907 cases, 15,872 accepted and 1,035 invalid, to the same rules since [#93](../amsterdam-parity/report.md).

- **Red first.** The [tests](../../tests/test_sprint_replay.py) failed without the script and pass 4/4 with it. They refuse nine faults, including a truncated, repeated, unsupported or failed row, and a wrong results digest. They skip without the corpus, so CI runs only the output-directory test. Their rows are invented to test the check and are not engine results.
- **Real rows less one:** refused.
- **Controls in each replay.** One gas unit too many fails as `gas-used`. A wrong rejection reason fails as `wrong-exception`. Each changes only its own case.

## Other local checks
`blood check` and `blood lint` clean. `blood test` 323/323 on VM and on native. Bridge tests 13/13 with the new binaries. `tools/ci/verify.sh` was not run here. The [sprint report](report.md) has it.

## Replay
```sh
. "$S/env"
S=$S bash evidence/sprint/replay.sh NEW_DIR
S=$S bash evidence/sprint/replay.sh --check NEW_DIR   # saved corpus files only
S=$S bash evidence/sprint/replay.sh --check NEW_DIR/amsterdam amsterdam
```
`BASE=earlier/full.jsonl` adds the per-case comparison. `S` defaults to `$HOME/sprint` and needs `corpus29`, `amsterdam`, `txenv` and `stateenv`. The env must set `REVM_FRAME`.

**Built fresh:** four Blood binaries and the backend, with an empty Blood store, object cache and Cargo target. **Reused:** Blood and Rust toolchains, downloaded crates, both Python environments, the corpus and `revm-frame`. This was a clean worktree with fresh output, not a new clone. The script refuses local changes to the code under test.

## Environment and cost
- Blood 0.0.21 (`ecd70744`), Clang 18.1.3, rustc 1.97.1, Python 3.12.3, Linux 7.0.0-44 x86-64, 8 CPUs.
- Replay took 114 s: build 50, corpus and check 62, the rest 2. CPU time was 306 s. Token cost is unknown.

| File | SHA-256 |
|---|---|
| `bevm-frame` | `5aa629348d28353d122ed6e5db3f4596683fc89a58848cdd1f2330e31b113c27` |
| `bevm-tx` | `8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618` |
| `eth-tx` | `1dfb3b4ed506ac2332f4d95f601f199312db8bccf81a6cb452d7d5786cbc217e` |
| `eth-trie` | `a7e93dba933fefd88a96b9cb380528ed7525efee4c62aa63096e3498e5b8b87c` |
| `native-precompile` | `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153` |
| `revm-frame`, prebuilt | `6c51085c9c1910122035ceb38e19bd07aaf7b6802dfe6afaf23dbd711468bbe3` |
| `full.jsonl` | `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64` |
| `full.json`, holds local paths | `07371fb7f9d373242c28f455dd5baff65faf8e8bd8ac61b11cabf601e80a58b5` |

Raw rows and logs are in `~/sprint/independent38`, outside Git.

## Limitations
- Blood and REVM share `revm-precompile`, so their agreement says nothing about precompile arithmetic. The EELS fixtures are the independent check. Sender recovery is Python.
- Passing rows do not record the rejection reason. The scorer compares it before writing a pass.
- `--check` finds damaged or inconsistent files. It cannot prove that an engine produced them. Only the full replay does that, and it refuses an existing directory.
- State fixtures publish no return data, and block-level behaviour is out of scope.
- This run did not use a directory made by `tools/evm/prepare.sh` and did not rerun REVM on the corpus. The [sprint report](report.md) has both. One x86-64 machine.
