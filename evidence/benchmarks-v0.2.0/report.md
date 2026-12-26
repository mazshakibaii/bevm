# Benchmarks of v0.2.0

26 December 2026 · engine and scripts `264d16b` (`v0.2.0`)

How fast does v0.2.0 run the four frozen transaction workloads, and did the changes since the [last report](../benchmarks-0.0.22/report.md) make it slower? **It ran the 256-transaction block 1.70× as fast as REVM, with a 95% interval of 1.69–1.71. It is not slower. On the same machine it ran the block 1.07× as fast as the engine of the last report.** Both comparisons were valid on the first attempt.

## Against REVM

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup | 95% interval |
|---|---:|---:|---:|---:|
| ETH transfer | 0.91 µs | 0.38 µs | **2.41×** | 2.37–2.44 |
| ERC-20 transfer | 2.91 µs | 1.94 µs | **1.50×** | 1.50–1.51 |
| Token swap | 13.69 µs | 9.88 µs | **1.38×** | 1.38–1.39 |
| Mixed block, 256 transactions | 1.35 ms | 0.80 ms | **1.70×** | 1.69–1.71 |

Times are medians for one sequence. Each speedup is the median of 36 paired time ratios, REVM over BEVM. Intervals come from 5,000 bootstrap resamples of whole pairs. Raw batches are in [revm.json](revm.json).

**Do not compare these times with the earlier ones.** Both engines ran faster here than in the last report, and REVM is the same program. Only the ratios within one run are comparable.

## Against the engine of the last report

Since `8d709dc`, the engine gained the other 14 forks from Frontier to Amsterdam, state on demand and observers. This run times v0.2.0 against that older engine, under the same rule and with the same compiler.

| Workload | `8d709dc` | v0.2.0 | v0.2.0 speedup | 95% interval |
|---|---:|---:|---:|---:|
| ETH transfer | 0.39 µs | 0.38 µs | **1.03×** | 1.02–1.04 |
| ERC-20 transfer | 2.00 µs | 1.95 µs | **1.03×** | 1.02–1.03 |
| Token swap | 10.54 µs | 9.86 µs | **1.07×** | 1.06–1.07 |
| Mixed block, 256 transactions | 0.85 ms | 0.80 ms | **1.07×** | 1.06–1.08 |

Raw batches are in [engine.json](engine.json). The runner labels the older engine `REVM`, because it takes the second program to be REVM.

**The cause is unknown.** No single change was timed here, and a different layout of the machine code can also move results by a few percent.

## Controls and uncertainty

Each run first times its second program against itself. Every interval must lie within 0.95 to 1.05.

| Time ratio | ETH | ERC-20 | Swap | Block |
|---|---:|---:|---:|---:|
| REVM against itself | 0.979–1.006 | 0.989–1.002 | 0.994–1.009 | 0.993–1.009 |
| `8d709dc` against itself | 0.989–1.009 | 0.997–1.003 | 0.995–1.010 | 0.992–1.002 |

- The shortest timed batch was 100.7 ms, over the 50 ms floor.
- BEVM took 0.589 of REVM's time on the block in the first 18 pairs and 0.586 in the last 18. ETH moved the most, from 0.411 to 0.426. Its last 18 pairs alone give 2.35×, which is below its 95% interval, so treat that row as the least certain.
- The run against the older engine was noisier. 33 of its 144 pairs were more than 5% away from their workload's median, against 10 of 144 in the REVM run, and single pairs ranged from 0.48 to 1.64. The medians of both halves still favour v0.2.0 on all four workloads.
- Steal time rose by 5 ticks in the REVM run and 11 in the other. The other CPUs were at most 0.2% busy on average.
- The intervals describe these runs on this machine. Another machine or another build can give a ratio outside them.

## Checks

| Check | Result |
|---|---|
| [Geth v1.17.12](geth.log) under Osaka rules | v0.2.0 and REVM each match its gas, logs, state root and receipts root on all four workloads |
| Timing preflight | All programs agree on every receipt and state. The checker refused one extra gas unit in every case |
| Osaka and Amsterdam replay and native tests | Passed on `264d16b` in CI before v0.2.0 was published |

## Method

The [rule](../../experiments/workloads/RULE.md), runner, checker and inputs are byte-identical to those of the last report. There are two departures. The rule names an AMD Boat VM, and this run used an Intel cloud container. The second run has the older BEVM engine where the rule has REVM.

This plan was written before any timing, and neither run needed the repeat that it allows:

```text
2026-12-26T19:32:15Z fixed before any timed batch
1. BEVM v0.2.0 (264d16b) against REVM, under RULE.md, CPU 3. Primary: block.
2. BEVM v0.2.0 (A) against BEVM 8d709dc (B), the engine of evidence/benchmarks-0.0.22, same rule, same inputs, CPU 3.
Each run once. run.py's own single repeat after a failed control is the only retry. Everything is published, valid or not.
```

| Item | Value |
|---|---|
| Machine | 4 virtual CPUs of an Intel Xeon, pinned to CPU 3, Linux 6.18.44 x86_64. The governor was unavailable |
| BEVM | Blood 0.0.22 `--release`, libLLVM 20.1, clang 18 with the [pinned linker](../../tools/release/pin-linker.sh) |
| REVM | 43.0.3 from the same lockfile, rustc 1.97.1 |
| Time | 19:33 to 19:38 UTC. The REVM run took 169.1 s and the other 96.5 s |

| Program | SHA-256 |
|---|---|
| BEVM v0.2.0 | `7b82d8098e7177986499429d29bbac801cebfe2fb1446e0517159416b00a0012` |
| BEVM `8d709dc` | `0305199ae5ef4de1c8bb0fdb0dce2578b152903ca8200d4fff0e5e6063011725` |
| REVM | `366a430db071268e578f8412fa9fa522ef08f20242051c35f1c181f8afc98836` |

The last two were built again and have the hashes of the last report.

## Reproduce

Start in a full clone on a quiet x86-64-v3 Linux machine with the [native prerequisites](../../docs/evm-replay.md#prerequisites), Go and uv. Change the CPU number to suit.

```bash
W=$(mktemp -d)
d=experiments/workloads
git worktree add --detach "$W/old" 8d709dc
git worktree add --detach "$W/new" 264d16b && cd "$W/new"
bash tools/release/pin-linker.sh "$W/linker" && export BLOOD_CC="$W/linker/bevm-cc"
bash $d/blood/build.sh "$W/engine" && bash $d/revm/build.sh "$W/rust" && python3 -B $d/fixtures/generate.py "$W/cases"
(cd "$W/old" && bash $d/blood/build.sh "$W/engine-old")
taskset -c 3 python3 -B $d/run.py "$W/engine/bevm-bench" "$W/rust/revm-bench" "$W/cases" "$W/revm"
taskset -c 3 python3 -B $d/run.py "$W/engine/bevm-bench" "$W/engine-old/bevm-bench" "$W/cases" "$W/previous"
bash $d/oracle/run.sh "$W/oracle" "$W/engine/bevm-bench" "$W/rust/revm-bench"
```

## Limits

The [limits of the 0.0.21 report](../transactions/performance/report.md#limits) on input reuse, fixed storage and scope still apply. This is in-memory execution of synthetic Osaka transactions on one x86-64 VM, not a block import time. No other fork was timed.

**Next decision.** Whether to time a workload with less repetition, where BEVM's table of recent hashes helps less.
