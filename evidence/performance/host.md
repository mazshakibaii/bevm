# Host checks of the new dispatcher (#47)

The host ran these checks apart from the workers' [engine report](report.md) and [build study](build.md), on private Boat VMs with Blood 0.0.21, Clang 18 and LLVM 20. The script and raw pairs below are from the host's archives. The full case logs remain private.

**Main result, for the final engine `0c0700b`: every regression check matched, and one of three transaction timings resolved. The arithmetic program ran 5.13 times as fast as at `6c9ff69`.** That is one synthetic program. It is not a speedup of the EVM in general or in production, and no gate has passed.

## Versions

| Version | Engine | Archive |
|---|---|---|
| **Final** | **`0c0700b`, built from `235f08b`** (`core` tree `93b8476`) | `probe3` |
| Interim 2 | `4ef5f62`, after the lint fix | `probe2` |
| Interim 1 | Early snapshot before the test-only splits, no commit given | `probe1` |
| Base | `6c9ff69` | The old side of every pair |

All three new versions have the same sizes. `bevm-frame` went from 354,568 to 370,952 bytes and `bevm-tx` from 497,928 to 514,312.

## Regression checks

| Check | Final engine |
|---|---|
| Frozen Osaka corpus without the Rust backend, 14,664 cases | 10,345 valid and 815 invalid passed, 3,504 unsupported, 0 host errors |
| All 14,664 records | Matched byte for byte, `full.jsonl` SHA-256 `f77623c5ad0b298a80e3eb0b2a379f6be478d16ada303a6e5dc25786cd74f355` |
| Stateless smoke, decoder rows | 235 of 235, 94 matched |
| Random frames from the `tests.test_vm_random` generator, seeds 47001 to 47003 | 12,000 byte-identical, plain and traced, of which 176 unsupported |
| Targeted tests | 16 passed |
| Transaction, typed, trie, deployment and similar tests | 61 passed, 1 skipped because it needs REVM |
| Blood tests | 342 passed in each of VM, native and release native |
| `blood check` and `blood lint` | Passed |
| `build.sh` against direct builds | Same bytes for all four programs |

The host reported matching results for both interim versions, except the last three rows, which it gave only for the final one. The unsupported cases are 2,782 CALL, 313 CALLCODE, 218 STATICCALL, 170 DELEGATECALL and 21 precompile targets. They are engine limits and not passes. These are regression checks, not a full replay with the precompile backend.

## Transaction timings

Use the [original driver](../../experiments/performance/txspeed.py) from the repository root with absolute paths to the two `bevm-tx` binaries identified below. The base binary is from `6c9ff69`. Run on an otherwise idle x86-64 Linux guest with CPU 2 available.

```bash
python3 -B experiments/performance/txspeed.py "$OLD/bin/bevm-tx" "$NEW/bin/bevm-tx"
```

[Final pairs](txspeed-03.log) · [Interim 2](txspeed-02.log) · [Interim 1](txspeed-01.log). Each timing row gives the case, A/A or A/B, pair index, batch count and both elapsed times in ns in A, B order. Odd pairs execute B first. The archive scripts use host-specific paths.

`txspeed.py` repeats one synthetic, already decoded transaction as JSONL through the old and new `bevm-tx`. The time includes the program's own input and output, but no sender recovery or external roots. Each version had one attempt on CPU 2: for each case 32 A/A pairs, then 32 alternating pairs, in batches of at least 50 ms. Output bytes, expected result and gas were checked. Intervals are percentile bootstraps with 5,000 resamples.

A case supports a finding only if its whole A/A interval is within 0.95 to 1.05. **Ratios here are old/new, so above 1 is faster.** The frame runs below use new/old.

| Version | Case | Old, µs | New, µs | Old/new, median of pairs | A/A | Reading |
|---|---|--:|--:|---|---|---|
| **Final** | **Arithmetic** | 220.142 | 43.978 | **5.1313 [4.7233, 5.3162]** | 1.0049 [0.9559, 1.0469] | **Faster** |
| | SSTORE/SLOAD | 13.693 | 13.524 | 0.9990 [0.9876, 1.0219] | 1.0132 [0.9814, 1.0453] | No difference resolved |
| | Empty | 14.024 | 14.826 | 0.9987 [0.9217, 1.0287] | 1.0264 [0.9919, 1.0561] | Control failed |
| Interim 2 | Arithmetic | 227.261 | 41.505 (see below) | 4.925 [4.788, 5.072] | [0.9454, 0.9823] | Control failed |
| | SSTORE/SLOAD | 13.589 | 13.759 | 0.991 [0.976, 1.023] | [0.970, 1.009] | No difference resolved |
| | Empty | 12.657 | 12.483 | 1.026 [0.9994, 1.067] | [0.968, 1.040] | No difference resolved |
| Interim 1 | Arithmetic | 245.712 | 49.991 | 4.937 [4.749, 5.099] | 0.994 [0.977, 1.027] | Faster, for that binary only |
| | SSTORE/SLOAD | 15.975 | 15.302 | 1.0300 [0.9948, 1.0606] | [0.946, 1.049] | Control failed |
| | Empty | 13.473 | 14.291 | 0.9853 [0.9433, 1.0072] | [0.973, 1.061] | Control failed |

- The arithmetic program makes 1,000 turns and uses 69,020 gas, 21,000 of it intrinsic. The ratios for the two halves of its pairs were 5.0578 and 5.1667 (final), 4.769 and 5.074 (interim 2), and 5.054 and 4.867 (interim 1).
- **Checked against the raw pairs.** For interim 2, the medians really are 227.261 and 41.505 µs. Their quotient is 5.48. The median of the 32 paired ratios is 4.9252. The interval estimates the latter, and the control still failed.

## Frame workload

The formal test is the frame workload in the [plan](../../experiments/performance/PLAN.md). Its primary case is `sum-squares`. It measures one frame inside the adapter, so its ratios and the ones above are not interchangeable.

| Run | Engine | `sum-squares`, new/old | Control | Reading |
|---|---|---|---|---|
| [run-01](run-01.json) | `4ef5f62` | 0.3010 [0.2884, 0.3358] | 1.0362 [0.9784, 1.0841] | Noisy, no finding |
| [run-02](run-02.json) | `0c0700b` | 0.2611 [0.2515, 0.2809] | 1.0045 [0.9666, 1.0607] | Noisy, no finding |

run-03 is the one repeat the plan allows for the noisy cases. This page was written without it. See the [engine report](report.md) for it and for the final reading of every case.

The plan was amended between run-01 and run-02. The engine then read the first PUSH1 of a frame directly, which made new binaries, and the pairs went from 30 to 40 and the target batch from 65 to 85 ms. In run-01 the three tiny frames screened at 1.10 to 1.15 times the old time. Two of them had a batch under 50 ms and the third had a noisy control, so run-01 is only a screen. It does not prove the slowdown that the frozen amendment calls real. In run-02 they have no finding.

## Identities

```text
8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618  base       bevm-tx
5eab6d335088acbd8db2a0f979e7b239d151ca26bb07c4c46216c00fc1750aa1  final      bevm-frame
123c43382edf51043d1f2d647abe82c4ac3e891ae3ddde86ae6369f1d5ee644d  final      bevm-tx
1cee861511df0f6a4d5d8bc8b79057a4c08d75f3ff34f5be56369208b8e971e4  final      runs/blood-performance/probe3-blood47.tgz
09a1f24ad808d2501e872699a9a076ff67e6c9e6b274a2aa6fe052db273bd867  interim 2  bevm-frame
9f6cdd596476a1b94f5450c0dee8f3884425164ffd99e340bdcbefd1595cd5f1  interim 2  bevm-tx
4b5e9fa1e528d3b47f2e724142f06bffa94a26421e060ef5db6dafc0014e8d37  interim 2  runs/blood-performance/probe2-blood47.tgz
d59bcd635cf8e0c98e1f712c45bf3bd8076521105aa446bb757ec1b7d495a81d  interim 1  bevm-frame
1cf5b96a801e921ac25e8a850ed8e1818655d2829dc4463e05809bb5326a677b  interim 1  bevm-tx
5db1c7b589d4ee8b4f38798f0b94df209683f290bfdba1ced5e714ec86b23c5a  interim 1  runs/blood-performance/probe1-blood47.tgz
43f02896f85f2a3ce86c8e94447ce771ef48820349dfe4afa54a73b01d7eb0fb  frame runs runs/blood-performance/frame-blood47.tgz
```

The archives are private, on the host. Nothing here was run against Rust or REVM, and nothing carries over to them.
