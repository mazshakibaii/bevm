# S05 · Can this machine support a paired frame cost screen?

24 December 2026 · [#5](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S05.md) · base 5aa680d · adapters 5419584677eab7ade129bb9377e413a708908376 · repeat rule 0e38977 · evidence and tests 0da8f97 · prerequisite S03, engine at 99c97c5 · Worker spend 0.04 person-days at 8 h/day, cap 1: about 20 minutes elapsed, including setup, failed builds, both runs and this report. Host review is not included. Operator and reviewer sign-off: **pending**.

**No. Timing is inconclusive for all three cases.** The batch contract works and wrong results abort. But REVM against itself failed the 0.95–1.05 gate in both runs, so the BEVM/REVM ratios below support no overhead figure.

## Results

Each run has 30 alternating pairs per case, one process per batch, and A/A before A/B. Both used the same binaries and vCPU.

| Run | Frames per batch | Case | A/A ratio, 95% interval | Gate | A/B ratio, 95% interval, **not usable** |
|---|---:|---|---|---|---|
| [run-01](run-01.json) | 2,000,000 | `exact-42` | 1.008, 0.974–**1.0505** | noisy | 0.471, 0.457–0.501 |
| | | `short-42` | 0.985, 0.953–1.018 | ok | 0.319, 0.301–0.340 |
| | | `revert-42` | 1.012, 0.962–**1.062** | noisy | 0.494, 0.457–0.521 |
| [run-02](run-02.json) | 5,600,000 | `exact-42` | 1.024, 0.982–**1.061** | noisy | 0.491, 0.482–0.514 |
| | | `short-42` | 1.003, 0.963–1.043 | ok | 0.327, 0.308–0.345 |
| | | `revert-42` | 1.011, 0.981–**1.068** | noisy | 0.458, 0.430–0.497 |

A/B is BEVM time over REVM time. `short-42` passed its own A/A gate, but it is also inconclusive because a failed control discards the whole run. The shortest batch in any pair was 71 ms, above the 50 ms floor. All 720 A/A and A/B batches returned the right status, gas and bytes.

| Fault | Outcome |
|---|---|
| BEVM built with PUSH0 costing 3 | Both runs: `exact-42 mismatch in status`, exit 1, no summary |
| Canned adapter with a wrong status, gas, output, count or `consistent`, on either side | Exit 1, no summary |
| One wrong frame inside a timed batch | `consistent` is false in both adapters |
| Noisy, short, missing or divergent run, or an A/A from another setup | `inconclusive`, no overhead field |

## Findings

1. **The checker itself can distort the result.** In the first adapter version, comparing REVM's empty `short-42` output cost about 200 ns, more than the frame. glibc's AVX-512 `memcmp` is slow for a zero-length compare at the unmapped address that Rust gives empty buffers. A C probe shows 209 ns there and 2 ns at a mapped address ([log](empty-check.log), [failing test](red-check.log)). Both adapters now skip the byte comparison for empty outputs. This was fixed before run-01.
2. **Timing variation also appeared outside the adapters.** Two loops that use no memory behaved differently on the same vCPU ([log](host-noise.log)). The one limited by clock speed varied by 1.6% (CV). The one limited by the core's execution width varied by 17%, from 0.48 to 0.90 ns. That fits another tenant sharing the physical core, but the guest cannot confirm it. Steal time was about 0.6% of each run.
3. **Longer batches did not fix it.** One repeat with 2.8 times the frames was allowed, under [a rule](run-02-rule.md) committed first. It failed on the same two cases. There was no third run.

The check costs little. These are medians in ns per check, run-01 then run-02 (archived in each `check-cost.json`):

| | `exact-42` | `short-42` | `revert-42` |
|---|---|---|---|
| BEVM | 5.9, 5.0 | 0.9, 0.8 | 4.7, 4.4 |
| REVM | 2.3, 1.9 | 1.0, 1.0 | 2.2, 2.1 |

The BEVM check costs about 3 ns more on 32-byte outputs. It is included in the frame times and was not subtracted.

## What is timed

Both adapters call the S03 engines directly. They warm up for 100,000 frames, take one untimed observation, then time exactly the requested count on the monotonic clock. Every frame's halt, gas and output is compared with the first. The halt decides the status. JSON, process start and warm-up are outside the timer. Neither side caches code or analyses it in advance.

The work inside a frame still differs:

- **REVM** copies the code, finds jump destinations, and reserves a 1,024-word stack and 4 KiB of memory for each frame.
- **BEVM** does none of that. It grows small buffers as needed, and its dispatch covers 39 opcodes.

The shared policy is raw uncached input with all engine-required analysis inside the timer. The analysis work is unequal. Treat any future clean ratio solely as the cost of the two complete adapter paths. Matched analysis remains untested. Even a clean ratio would mostly compare setup for a six-instruction frame. It would say nothing about Blood against Rust, or about production throughput.

## Build and environment

| | BEVM | REVM |
|---|---|---|
| Compiler | Blood 0.0.21, libLLVM 20.1, Clang 18.1.3 | rustc 1.97.1, `revm-interpreter` 43.0.2 at 6b2e655b |
| Profile | `--release`, x86-64-v3, overflow checks on | opt-level 3, thin LTO, x86-64-v3, overflow checks on |
| Allocator | glibc malloc | glibc malloc |
| SHA-256 | `378932eec3726fa313f0394400f744f0c06527c4065e3ffbdd3251f9f2fc8d7d` | `99694860ac1bda05d1762fce54faa2de64e0e7bcd185cb95faf9f695845d25bb` |

CPU target and overflow checks now match, unlike in S03. LTO, code generator version and inlining do not. Rust's precompiled standard library keeps its own flags. [build.log](build.log) has the flags, every crate feature, test results and digests.

Boat sandbox, AMD EPYC KVM guest (family 26), 4 vCPUs, Ubuntu 24.04.4, kernel 7.0.0-44, glibc 2.39. Runner and adapters were pinned to vCPU 3. The host core, its sharing and its frequency policy are not visible. The sandbox's own agent services stayed on, using a few percent of a CPU in total.

**Missing profiles:** a dedicated or bare-metal x86-64 core, arm64, and REVM's own release profile without the matched flags. None was measured.

## Reproduce

Needs the S03 tools, with `clang-18` and `libllvm20`. Use new directories and leave the machine idle for the second command.

```sh
bash experiments/bench/build.sh /tmp/s05                                              # about 45 s
taskset -c 3 python3 -B experiments/bench/screen.py /tmp/s05 /tmp/s05-run             # about 5 min
python3 -B experiments/bench/verdict.py runs/S05/pairs/run-02/aa runs/S05/pairs/run-02/ab # exits 1, inconclusive
bash tools/ci/verify.sh
```

run-01 used the same script at 5419584, with an 80 ms batch target. It takes about 2 minutes. Each run directory holds the pilot, metadata, exact kit commands with exit codes, raw pairs, summaries, check costs, CPU counters and verdict. `rawSHA256` in each summary covers its raw pairs.

At 0da8f97 `verify.sh` exits 0 with 114 repository tests (10 skipped), 10 kit tests and 10,000 toy traces. Four of the skips are this issue's native tests, which `build.sh` runs. `tools/blood/check.sh` exits 0 with 9 VM tests.

## Failures and assumptions

- [red.log](red.log) is the first failing run, before `verdict.py` existed.
- The first full build failed because Blood's VM has no clock. The VM now runs only the engine's tests, and native runs all ten.
- The measured build reused crates downloaded by that first build. Cargo checks them against the lockfile. The build was not repeated to compare digests.
- The binaries are not kept. Rebuild them from 5419584.
- Two attempts were made, so one passing would have been weaker evidence than a single pass.
- The tiny profile only. No wide, transaction, state or block workload.

## Host review

The private host keeps the original runs under `runs/S05/pairs` and the pre-publication worker revisions (0e38977, 0da8f97 and 89559c7) in `runs/S05/worker.bundle`, based on 5419584. The repository carries the summaries and [archive checksums](archive.sha256). To check all archived inputs from the root run `(cd runs/S05 && sha256sum -c ../../evidence/S05/archive.sha256)`. Set `S05_PAIRS` to an absolute path to the restored pairs directory for an independent replay elsewhere. Without it, CI uses synthetic pairs and the committed summaries. Reproduce the [empty comparison probe](../../experiments/bench/empty_check.c) with `gcc -O2 -fno-builtin experiments/bench/empty_check.c -o /tmp/m && taskset -c 3 /tmp/m` on the listed profile. Its address 1 is a machine-specific diagnostic, outside the measured workload.

An independent calculation reproduced every interval and median ratio from 360 pairs. At 89559c7 a synthetic A/A with different binaries and an A/B with identical binaries both produced a verdict. The verdict now rejects both. The wrong-build check also requires the first partial result to show the expected gas exhaustion. An absent result cannot demonstrate fault detection. Both added regression tests failed before these changes. Run `python3 -B -m unittest tests.test_bench` to check the stored runs. The measured code and raw observations are unchanged.

## Recommendation

Quote no BEVM/REVM time from this work. Keep the adapters and rerun the same screen on a dedicated x86-64 core with the sibling thread idle, then on arm64. Run `host_noise.c` first: if its wide loop varies by more than a few percent, the screen is likely to fail again. This matters only if the Blood branch continues. S03 already recommends REVM for the product, and nothing here changes that. G1 stays with its named owner.
