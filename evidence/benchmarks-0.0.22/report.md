# Benchmarks with Blood 0.0.22

24 December 2026 · engine and scripts `8d709dc`

How fast does BEVM run the four frozen transaction workloads when Blood 0.0.22 builds it? **On one cloud VM it ran the 256-transaction block 1.60× as fast as REVM, with a 95% interval of 1.52–1.63.** The comparison was valid on the first attempt.

The [0.0.21 report](../transactions/performance/report.md) gave 1.62× on another machine. The interpreter loop has had only comment changes since then. The code around precompile calls did change, but these workloads call no precompile.

## Against REVM

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup | 95% interval |
|---|---:|---:|---:|---:|
| ETH transfer | 1.39 µs | 0.57 µs | **2.34×** | 2.13–2.44 |
| ERC-20 transfer | 4.24 µs | 2.91 µs | **1.43×** | 1.40–1.50 |
| Token swap | 19.70 µs | 15.09 µs | **1.30×** | 1.24–1.35 |
| Mixed block, 256 transactions | 1.94 ms | 1.20 ms | **1.60×** | 1.52–1.63 |

Times are medians for one sequence. Each speedup is the median of 36 paired time ratios, REVM over BEVM. Intervals come from 5,000 bootstrap resamples of whole pairs. Raw batches are in [revm.json](revm.json).

**Do not compare these times with the earlier ones.** This machine is slower for both engines. Only the ratios within one run are comparable.

## Did the new compiler change the speed?

**Unknown.** The same engine source was built with 0.0.21 and 0.0.22 and compared under the same rule. The rule first times one program against itself, and that control failed in both allowed attempts, so the two compilers were never timed against each other. The machine was too noisy to resolve a small difference. [compiler.json](compiler.json) keeps both attempts. The runner labels the 0.0.21 build REVM there.

| 0.0.21 build against itself, time ratio | ETH | ERC-20 | Swap | Block |
|---|---:|---:|---:|---:|
| Attempt 1 | **0.9497**–1.020 | 0.972–1.030 | 0.989–1.035 | 0.978–**1.052** |
| Attempt 2 | **0.949**–1.039 | 0.975–1.041 | 0.977–**1.117** | **0.948**–1.035 |

Bold values are outside the limits of 0.95 and 1.05.

## Controls and uncertainty

| REVM against itself, time ratio | ETH | ERC-20 | Swap | Block |
|---|---:|---:|---:|---:|
| Interval | 0.986–1.0499 | 0.990–1.007 | 0.979–1.013 | 0.987–1.010 |

- The ETH control passed by 0.0001. Treat that row as the least certain. Its interval is also the widest.
- The shortest timed batch was 55.5 ms, over the 50 ms floor.
- BEVM took 0.647 of REVM's time on the block in the first 18 pairs and 0.618 in the last 18. Both halves favour BEVM.
- Steal time rose by 77 ticks in the REVM run. The other CPUs were 0.3% busy on average.

## Checks

| Check | Result |
|---|---|
| [Geth v1.17.12](geth.log) under Osaka rules | BEVM and REVM each match its gas, logs, state root and receipts root on all four workloads |
| Timing preflight | Both engines agree on every receipt and state. The checker refused one extra gas unit in every case |
| Osaka replay and native tests | Passed with this compiler and the same `core/`. See the [0.0.22 verification](../toolchain-0.0.22/report.md) |

## Method

The [rule](../../experiments/workloads/RULE.md), runner, checker and inputs are byte-identical to those of the 0.0.21 report. There is one departure. The rule names an AMD Boat VM, and this run used an Intel cloud container.

| Item | Value |
|---|---|
| Machine | 4 virtual CPUs of an Intel Xeon at 2.10 GHz, pinned to CPU 3, Linux 6.18.44 x86_64. The governor was unavailable |
| BEVM | Blood 0.0.22 `--release`, libLLVM 20.1, clang 18.1.3 with the [pinned linker](../../tools/release/pin-linker.sh) |
| REVM | 43.0.3 from the same lockfile, rustc 1.97.1 |
| Time | 17:33 to 17:38 UTC. The REVM run took 142.7 s, the two compiler attempts 52.4 s and 58.4 s |

| Program | SHA-256 |
|---|---|
| BEVM, Blood 0.0.22 | `0305199ae5ef4de1c8bb0fdb0dce2578b152903ca8200d4fff0e5e6063011725` |
| BEVM, Blood 0.0.21 | `6661ef910708d11e17a81d44ed85ff01682e024188c09ad2a51e852868c03ad6` |
| REVM | `366a430db071268e578f8412fa9fa522ef08f20242051c35f1c181f8afc98836` |

The REVM binary was built again, so its hash differs from the earlier report.

## Reproduce

Start in a full clone on a quiet x86-64-v3 Linux machine with the [native prerequisites](../../docs/evm-replay.md#prerequisites), Go and uv. Change the CPU number to suit.

```bash
W=$(mktemp -d)
d=experiments/workloads
git worktree add --detach "$W/new" 8d709dc && cd "$W/new"
bash tools/release/pin-linker.sh "$W/linker" && export BLOOD_CC="$W/linker/bevm-cc"
bash $d/blood/build.sh "$W/engine" && bash $d/revm/build.sh "$W/rust" && python3 -B $d/fixtures/generate.py "$W/cases"
taskset -c 3 python3 -B $d/run.py "$W/engine/bevm-bench" "$W/rust/revm-bench" "$W/cases" "$W/revm"
bash $d/oracle/run.sh "$W/oracle" "$W/engine/bevm-bench" "$W/rust/revm-bench"
```

## Limits

The [limits of the 0.0.21 report](../transactions/performance/report.md#limits) on input reuse, fixed storage and scope still apply. This is in-memory execution of synthetic transactions on one x86-64 VM, not a block import time. The [standalone frames](../performance/revm.md) were not timed again.

**Next decision.** Whether the compiler comparison is worth a quieter machine.
