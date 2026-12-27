# Transactions against a REVM built for speed (#136)

27 December 2026 · BEVM after v0.2.0, commit `73d91dd` · Blood 0.0.24 · REVM 43.0.3, Rust 1.97.1

**Question.** The published timings compare BEVM with a REVM that wasn't built for speed. How much of BEVM's lead is left when REVM is built for speed?

**Answer.** Less, but BEVM is still faster on all six workloads. **It ran the 256-transaction block 1.17× as fast as the fast REVM, with a 95% interval of 1.16 to 1.17.** Against the REVM of the published figures it was 1.81× in the same session, so REVM's build accounts for about four fifths of that lead. All three comparisons were valid on the first attempt.

## Against the fast REVM

This is the comparison to quote. Its primary result is the mixed block.

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup | 95% interval | Time ratio | 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| ETH transfer | 0.71 µs | 0.36 µs | **1.99×** | 1.97–2.00 | 0.503 | 0.499–0.508 |
| ERC-20 transfer | 2.36 µs | 1.87 µs | **1.26×** | 1.25–1.26 | 0.793 | 0.792–0.797 |
| Token swap | 9.95 µs | 9.41 µs | **1.06×** | 1.05–1.06 | 0.947 | 0.945–0.951 |
| **Mixed block** | **0.87 ms** | **0.74 ms** | **1.17×** | **1.16–1.17** | **0.857** | **0.852–0.860** |
| `crowd` | 1.00 ms | 0.83 ms | **1.21×** | 1.20–1.21 | 0.829 | 0.826–0.832 |
| `spread` | 1.05 ms | 0.87 ms | **1.20×** | 1.20–1.21 | 0.832 | 0.828–0.836 |

`crowd` and `spread` are new. They have the 256 steps of the mixed block, but each user comes once instead of 32 users coming back. `spread` also has a pool and two tokens for each four steps instead of one pool for all.

Both engines remember recent hashes. This is how many of a sequence's hashes each finds in its table, counted apart from the timing:

| Workload | Hashes | BEVM | Fast REVM |
|---|---:|---:|---:|
| ERC-20 transfer | 3 | 1 | 1 |
| Token swap | 12 | 6 | 8 |
| Mixed block | 1,152 | 981 (85%) | 1,055 (92%) |
| `crowd` | 1,152 | 702 (61%) | 703 (61%) |
| `spread` | 1,152 | 639 (55%) | 640 (56%) |

An ETH transfer has none. **`crowd` and `spread` lower the hit rate, but they don't show what happens when hits are rare.**

The time ratio is BEVM's time over REVM's, as the rule defines it: the median of 36 paired ratios. The speedup is one over that ratio. Times are medians for one sequence, so dividing them can give a slightly different figure. Raw batches are in [result.json](result.json) and the driver's output is in [timing.log](timing.log).

## Against the REVM of the published figures

The same BEVM binary against the same REVM binary as in the [v0.2.0 report](../benchmarks-v0.2.0/report.md).

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup | 95% interval | Time ratio | 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| ETH transfer | 0.91 µs | 0.36 µs | 2.55× | 2.52–2.57 | 0.392 | 0.388–0.396 |
| ERC-20 transfer | 2.91 µs | 1.87 µs | 1.55× | 1.55–1.56 | 0.644 | 0.641–0.646 |
| Token swap | 13.55 µs | 9.42 µs | 1.44× | 1.43–1.44 | 0.695 | 0.694–0.697 |
| Mixed block | 1.35 ms | 0.74 ms | 1.81× | 1.80–1.82 | 0.553 | 0.551–0.557 |
| `crowd` | 1.38 ms | 0.83 ms | 1.66× | 1.65–1.67 | 0.602 | 0.600–0.606 |
| `spread` | 1.37 ms | 0.87 ms | 1.57× | 1.56–1.58 | 0.637 | 0.634–0.641 |

v0.2.0 had 1.70× on the block. That was an older engine, an older compiler and another run, so this report can't say what the difference to 1.81× comes from.

## How much REVM's build is worth

The old REVM build against the fast one. Here the ratio is old over fast, so it is also the speedup of the fast build.

| Workload | Old build | Fast build | Speedup | Time ratio | 95% interval |
|---|---:|---:|---:|---:|---:|
| ETH transfer | 0.90 µs | 0.70 µs | 1.27× | 1.275 | 1.266–1.287 |
| ERC-20 transfer | 2.92 µs | 2.36 µs | 1.23× | 1.233 | 1.228–1.240 |
| Token swap | 13.55 µs | 9.94 µs | 1.36× | 1.364 | 1.358–1.371 |
| Mixed block | 1.35 ms | 0.87 ms | 1.55× | 1.551 | 1.540–1.558 |
| `crowd` | 1.38 ms | 1.00 ms | 1.38× | 1.377 | 1.371–1.385 |
| `spread` | 1.37 ms | 1.04 ms | 1.31× | 1.312 | 1.304–1.319 |

So part of the old lead was REVM's build. A lead is how much longer REVM took than BEVM:

| | ETH | ERC-20 | Swap | Block | `crowd` | `spread` |
|---|---:|---:|---:|---:|---:|---:|
| Old REVM took longer by | 155% | 55% | 44% | 81% | 66% | 57% |
| Fast REVM took longer by | 99% | 26% | 6% | 17% | 21% | 20% |
| Share of the lead that came from the build | 36% | 53% | 87% | 79% | 69% | 65% |

The last row is worked out from the ratios of two comparisons in this session. It has no interval of its own.

## What the numbers mean

- **Most of the published lead on contracts was a difference in builds.** From 53% to 87% of it goes away. On ETH transfers most of it stays.
- **BEVM also leads when users don't come back, as far as this was tested.** Even then its table answers 61% and 55% of the hashes. No workload here has rare hits. BEVM and the fast REVM both remember recent hashes, and the old REVM doesn't. Against the old one, BEVM's lead falls from the block to `crowd` to `spread`. Against the fast one, it is slightly larger on those two than on the block.
- **The swap is close.** A lead of 6% is small enough for another machine or a new build of either program to change it.
- What each setting of the fast build adds was not measured. Neither was the reason for what is left of the lead.

## What they don't mean

- **This engine is not a release.** It is v0.2.0 plus later work, built from commit `73d91dd` with another compiler. v0.2.0 itself was not timed against the fast REVM.
- **These are not whole blocks.** There BEVM took [1.09 times as long](../whole-blocks-hashing/report.md) as REVM, with signatures, receipts and roots, and 0.96 times as long with a [newer signature library](../signer-recovery/report.md). That comparison already used the fast settings.
- They say nothing about cold starts, disk, real chain traffic, arm64, tail latency or memory use. All six workloads are synthetic and run in memory on one VM, and other forks than Osaka were not timed.
- Some choices favour REVM. It analyses bytecode outside the timer, while BEVM looks for jump destinations inside it. The rows of its hash table are also in the processor's cache when a pass starts.
- One choice favours BEVM. REVM's table forgets a sequence's hashes before each pass, because every pass is the same. In a running node it would still hold popular entries from earlier blocks.

## Controls and uncertainty

Each comparison first times its second program against itself. Every 95% interval must lie within 0.95 to 1.05.

| Time ratio | ETH | ERC-20 | Swap | Block | `crowd` | `spread` |
|---|---:|---:|---:|---:|---:|---:|
| Fast REVM, before the first comparison | 0.996–1.013 | 0.998–1.009 | 0.992–1.008 | 0.998–1.007 | 0.993–1.001 | 0.994–1.007 |
| Old REVM, before the second | 0.989–1.011 | 1.000–1.003 | 0.998–1.004 | 0.988–1.005 | 0.995–1.003 | 0.995–1.002 |
| Fast REVM, before the third | 0.999–1.012 | 0.990–1.009 | 0.999–1.007 | 0.994–1.001 | 0.997–1.007 | 0.996–1.007 |

- The shortest timed batch was 101.8 ms, over the 50 ms floor.
- Against the fast REVM, ETH moved the most between the first 18 pairs and the last 18, from 0.507 to 0.501. The block moved from 0.856 to 0.857.
- 9 of the 648 pairs were more than 5% away from the median of their workload. None was dropped.
- Steal time rose by 5, 3 and 1 ticks. The other CPUs were at most 0.3% busy on average.
- The intervals describe one session on one shared VM. Another machine can give ratios outside them.

## Checks

| Check | Result |
|---|---|
| Geth v1.17.12 under Osaka rules | All three programs match its receipts, gas, logs, accounts and slots on all six workloads. Every timed batch had to repeat them |
| Fast REVM's table of hashes | Forgets the sequence before each pass, by [its own test](../../experiments/fast-revm/revm/forget.rs). Since the run, [test_run.py](../../experiments/fast-revm/test_run.py) also checks that the patch of the timed program makes this call before each pass |
| Files during the run | No binary, input or script changed |

Official tests of this engine are in the [Blood 0.0.24 report](../toolchain-0.0.24/report.md) and in CI, not here.

## How Reth builds its releases

After the run we compared the fast REVM with the source of Reth v2.12.1, commit `749867f`, and its release for x86-64 Linux. Every setting that we chose for speed is there:

| Setting of the fast REVM | In Reth v2.12.1 |
|---|---|
| Full LTO, one codegen unit | Profile `maxperf` in [Cargo.toml](https://github.com/paradigmxyz/reth/blob/v2.12.1/Cargo.toml#L319), which [release.yml](https://github.com/paradigmxyz/reth/blob/v2.12.1/.github/workflows/release.yml#L100) uses |
| x86-64-v3 | [release.yml](https://github.com/paradigmxyz/reth/blob/v2.12.1/.github/workflows/release.yml#L102), which adds `pclmulqdq`. The fast REVM doesn't |
| jemalloc, assembly Keccak, process-wide table of recent hashes | On by default in [bin/reth/Cargo.toml](https://github.com/paradigmxyz/reth/blob/v2.12.1/bin/reth/Cargo.toml) |
| foldhash in maps with the default hasher | `map-foldhash` in [Cargo.toml](https://github.com/paradigmxyz/reth/blob/v2.12.1/Cargo.toml#L458) |
| No profile-guided optimisation | None in the release workflow, the Makefile or the Dockerfiles |

Two of Reth's default features are not in the fast REVM. `jit` can compile hot contracts, but a node only does so with `--jit`. `gmp` is a library for large numbers. We didn't look at whether Reth uses other versions of REVM's libraries, or check a published file against that workflow.

## Inputs

[RULE.md](../../experiments/fast-revm/RULE.md) was written and committed before any timing. The driver ran once, and no comparison needed the repeat that the rule allows.

| Item | Value |
|---|---|
| Machine | 4 virtual CPUs of an Intel Xeon, pinned to CPU 3, Linux 6.18.44 x86_64. The governor was unavailable |
| BEVM | Blood 0.0.24 `--release`, x86-64-v3, libLLVM 20.1 |
| Fast REVM | 43.0.3, x86-64-v3, fat LTO, 1 codegen unit, jemalloc, assembly Keccak, foldhash in maps with the default hasher, 131,072 remembered hashes |
| Old REVM | 43.0.3, generic x86-64, thin LTO, system allocator, Rust Keccak, no remembered hashes |
| Time | 06:56 to 07:17 UTC. The comparisons took 399, 431 and 362 s |

| File | SHA-256 |
|---|---|
| BEVM | `b4fc577c308d0049ce3d3b9f2e97cf482cd32693b658b73a519cdeb302351857` |
| Fast REVM | `8b0f4b1925cd2704a7a1890a2d7671a64473862aaeef26747a7c4d12657a32ee` |
| Old REVM | `366a430db071268e578f8412fa9fa522ef08f20242051c35f1c181f8afc98836` |
| `crowd.jsonl` | `3cf796b18bd4d31b360ec670157cb3f9f6cf1211d21ca54cfd975b735e4a5bdb` |
| `spread.jsonl` | `7df3a92ed2f5cb55a0f7ce6ab320a8e83f962c63d89429725ceed55cf0ef383b` |

[result.json](result.json) has the hashes of the other inputs, the rule, the pins and the runners.

## Reproduce

Check out commit `73d91dd` and follow the [commands of the experiment](../../experiments/fast-revm/README.md#run). There, `git rev-parse HEAD:core` prints `4430191144a3f56c39de32900155e8d14ecd0b6d`. Later commits have another tree, because tests in `core/` changed. All three programs were built again after the run and had the same SHA-256.

BEVM's hash hits come from a copy of that commit with two counters in `known_hash` of `core/bevm/hashes.blood`, one for each call and one for each answer from the table. REVM's come from the test in `forget.rs`.

**Next decision.** Whether the speed work now aims at token swaps, where the lead is smallest, or at signatures, which decide whole blocks. The owners also choose whether later reports keep timing the old REVM build.
