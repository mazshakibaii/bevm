# Osaka transaction benchmarks against REVM

How long does each engine take to execute the same sequence of transactions and commit each change in memory? On one Boat VM, **REVM ran the 256-transaction block body 1.72× as fast as BEVM**. The interval for that factor was 1.68–1.77. Both engines matched Geth. This measures the transaction APIs and their state handling, including each engine’s usual bytecode reuse policy.

## Results

| Workload | REVM (Rust) | BEVM (Blood) | REVM speedup |
|---|---:|---:|---:|
| ETH transfer | 0.97 µs | 1.07 µs | **1.11×** |
| ERC-20 transfer | 3.15 µs | 5.45 µs | **1.74×** |
| Token swap | 15.87 µs | 29.10 µs | **1.85×** |
| Mixed block, 256 transactions | 1.55 ms | 2.63 ms | **1.72×** |

The first run passed all four REVM self-comparisons. There was no retry. We alternated engine order over 36 pairs per case. For each pair we divide BEVM time by REVM time. We report the median of those ratios, with 95% intervals from 5,000 bootstrap resamples of whole pairs. The separate median times above can give a slightly different ratio. The shortest timed batch across all controls and comparisons took 73.7 ms, above the 50 ms floor.

| Case | Sequences per batch | REVM self-test 95% interval | BEVM / REVM time | 95% interval | REVM Ggas/s | BEVM Ggas/s |
|---|---:|---:|---:|---:|---:|---:|
| eth | 94,844 | 0.980–1.034 | 1.112 | 1.064–1.126 | 21.69 | 19.55 |
| transfer | 30,529 | 0.983–1.014 | 1.736 | 1.707–1.766 | 10.88 | 6.29 |
| swap | 6,396 | 0.984–1.035 | 1.850 | 1.807–1.875 | 4.95 | 2.70 |
| block | 57 | 0.969–1.006 | 1.719 | 1.680–1.771 | 6.96 | 4.09 |

The last two columns show billions of gas per second of timed execution. The mixed block is the primary comparison. Its first and second halves gave ratios of 1.692 and 1.723. See [every paired batch and hash](result.json) and the [run log](record.log).

## Revisions and machine

On 24 December 2026 we built the adapters at `6f62726` on two separate Boat machines. Both binaries matched byte for byte between machines. See the [second build and focused checks](checks.log). The paired timing run used [the frozen rule and runner at 46f809e](https://github.com/mazshakibaii/bevm/tree/46f809e3db182e956d4dd787280e7fd5222dd5ee/experiments/workloads). The [Geth check](oracle.log) at `014c76f` used identical binaries and input hashes. The engine is unchanged from the [optimized replay](../performance/revm.md#replay-with-precompiles). After review, we clarified the timing boundary in comments and closed the CPU and memory metadata files explicitly to fix Python resource warnings. The raw hashes refer to the frozen versions.

- AMD EPYC guest, 8 vCPUs, pinned to CPU 7. Host model and governor unavailable. Linux 7.0.0-44-generic, glibc 2.39, Python 3.12.3, libLLVM 20.1.2, Clang 18.1.3, GNU ld 2.42. See the [Blood](blood.log) and [Rust](revm.log) build logs.
- The controlled run took 101.1 seconds. The first 20 minutes of work through 06:53:52 UTC used $0.07008 at Boat’s list rate across three VMs, shared with the review. This excludes subsequent review and CI. Final charges and model token totals were unavailable. Guest steal time increased by 30 ticks. The workload and control batches stayed above the predeclared minimum. This is a single-machine measurement. No release or investment decision follows from it.

## Workloads and timer

All inputs are synthetic Osaka type 0 transactions with explicit senders and preloaded accounts. The block shares one evolving state across 64 ether transfers, 128 token transfers and 64 swaps. The [fixture guide](../../experiments/workloads/fixtures/README.md) describes the contracts.

| Case | Transactions | Logs | Gas |
|---|--:|--:|--:|
| `eth` | 1 | 0 | 21,000 |
| `transfer` | 1 | 1 | 34,295 |
| `swap` | 1 | 4 | 78,575 |
| `block` (primary) | 256 | 384 | 10,765,456 |

The [rule](../../experiments/workloads/RULE.md) was written before any timed pair. Each batch starts a process, makes one untimed warm-up pass, then times N passes from fresh state copies. The timer covers validation, execution, fees, logs and in-memory commits. Parsing, prestate copies, result checks and cleanup are untimed. One pair of clock readings per sequence has a larger relative cost for the short cases.

## Differences between the builds

- REVM analyses bytecode once, before its timer. BEVM finds jump targets during execution, inside its timer, and repeats this for each frame that jumps.
- BEVM copies account code on account reads and scans all storage entries after each transaction. Both are timed. REVM uses `CacheDB`, with shared bytecode.
- Blood 0.0.21 builds with `--release` and targets x86-64-v3 by default. Rust 1.97.1 uses `opt-level` 3, thin LTO and generic x86-64 with 16 codegen units. Blood kept overflow checks on. Rust used its normal release setting of off and LLD 22.1.6. We did not isolate the effect of the flag or target differences. REVM 43.0.3 comes from the repository’s pinned v120 revision `6b2e655b`.

## Checks

1. Both engines must agree on success, output, gas, ordered logs and full state after every transaction.
2. The [checker](../../experiments/workloads/fixtures/check.py) derives everything except gas from the inputs. Expected gas comes from py-evm 0.12.1b1 on Prague. The contracts use operations common to both forks. Geth checks Osaka directly.
3. Geth v1.17.12 replayed all four cases under Osaka rules. Both engines matched its results, state roots and receipts roots, recorded in [oracle.json](oracle.json). The checker reconstructs roots from the emitted allocations and receipts, outside the timer.
4. Every timed pass must repeat the reference receipts. The last pass must also repeat the final state.

The checker refused one extra gas unit in every case. The runner passed 22 tests and the fixtures passed 10, including the independent Python execution checks. In a [separate manual check](checks.log), we passed the unmodified Blood block replies to `oracle/agree.py` against the Geth output. Then we made four independent changes at `block-203-swap`. We added one gas unit, reversed the four logs, changed one storage value or exchanged replies 203 and 204. All four failed at the altered transaction. The committed unit tests cover simpler mutations.

## Failure found

The first reference run reported 8,985,456 gas for the block, 1,780,000 too low. The first swap exposed a 5,000 gas discrepancy. Our py-evm harness skipped `lock_changes()`, so warm access records carried over between transactions. BEVM's replies exposed the error. We added the missing call and regenerated the file with py-evm alone. A regression test covers it. During development, the oracle shell wrapper also masked a checker failure inside an `echo`. A deliberately wrong reply exposed this and the corrected wrapper returned a failure. Both corrections preceded the corresponding final checks.

## Reproduce

Use a clean checkout of `014c76f` for the measured scripts and the Geth verifier together. Start at the repository root on x86-64-v3 Linux with the [native prerequisites](../../docs/evm-replay.md#prerequisites), Cargo and Rust 1.97.1, Python and taskset. The last command needs Go and `uv`. Use a quiet machine for timing. The driver handles the one permitted control retry itself.

```sh
W=$(mktemp -d)
d=experiments/workloads
bash "$d/blood/build.sh" "$W/blood"
bash "$d/revm/build.sh" "$W/rust"
python3 -B "$d/fixtures/generate.py" "$W/cases"
python3 -B "$d/run.py" --check-only "$W/blood/bevm-bench" "$W/rust/revm-bench" "$W/cases"
taskset -c 7 python3 -B "$d/run.py" "$W/blood/bevm-bench" "$W/rust/revm-bench" "$W/cases" "$W/results"
bash "$d/oracle/run.sh" "$W/oracle" "$W/blood/bevm-bench" "$W/rust/revm-bench"
```

## Exclusions

Coverage is every transaction in the synthetic block. Full block processing is outside this test, including headers, system calls, withdrawals, requests and root calculation by the engines. Signatures, disk, cold starts, memory use, arm64, contract creation and precompiles are also excluded.

## Next experiment

Vary the number of loaded slots while holding the touched slots fixed. [State.end_transaction](../../core/bevm/state.blood#L279) visits every loaded slot. Separately measure the cost of copying contract code and rescanning jump destinations. The current comparison cannot attribute the gap to any one of these costs.
