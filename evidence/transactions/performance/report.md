# Faster Osaka transactions in Blood (#54)

24 December 2026 · base `1380d7b` · engine `9b908ce`

How much faster can BEVM run the four frozen transaction workloads without changing a result? **On one Boat VM the new engine ran the 256-transaction block 1.62× as fast as REVM, with a 95% interval of 1.56–1.67.** It ran the same block 2.55× as fast as the previous Blood engine. Both comparisons were valid on the first attempt and no row is inconclusive.

The [Blood 0.0.22 report](../../benchmarks-0.0.22/report.md) holds the current result. The [#51 report](../../workloads/report.md) holds the earlier one, where REVM led on all four workloads. It describes the engine before these changes.

## Against REVM

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup | 95% interval |
|---|---:|---:|---:|---:|
| ETH transfer | 0.77 µs | 0.40 µs | **1.92×** | 1.87–1.96 |
| ERC-20 transfer | 2.47 µs | 1.87 µs | **1.33×** | 1.31–1.35 |
| Token swap | 12.42 µs | 9.16 µs | **1.34×** | 1.31–1.35 |
| Mixed block, 256 transactions | 1.26 ms | 0.77 ms | **1.62×** | 1.56–1.67 |

Times are medians for one sequence. Each speedup is the median of 36 paired time ratios, REVM over BEVM, so it can differ from the ratio of the two medians. Intervals come from 5,000 bootstrap resamples of whole pairs.

## Against the previous Blood engine

This run used the same protocol with the engine at `1380d7b` as the control. It is a separate run, so its times should not be mixed with the table above.

| Workload | Previous BEVM | New BEVM | Speedup | 95% interval |
|---|---:|---:|---:|---:|
| ETH transfer | 0.88 µs | 0.44 µs | **2.00×** | 1.95–2.06 |
| ERC-20 transfer | 4.63 µs | 2.11 µs | **2.22×** | 2.12–2.29 |
| Token swap | 25.24 µs | 10.82 µs | **2.36×** | 2.25–2.43 |
| Mixed block, 256 transactions | 2.35 ms | 0.90 ms | **2.55×** | 2.47–2.66 |

## Controls and uncertainty

The [rule](../../../experiments/workloads/RULE.md) first times B against itself. Every 95% interval must lie within 0.95–1.05 and every batch must last at least 50 ms. All eight controls passed.

| Control, time ratio | ETH | ERC-20 | Swap | Block | Shortest batch in the run |
|---|---:|---:|---:|---:|---:|
| REVM against itself | 0.987–1.016 | 0.996–1.009 | 0.980–1.003 | 1.002–1.034 | 74.9 ms |
| Previous BEVM against itself | 0.964–1.014 | 0.980–1.013 | 0.963–1.018 | 0.979–1.008 | 80.6 ms |

- The REVM block control stayed inside the limits but its interval excludes 1, so a small bias on that row cannot be ruled out.
- The block ratio drifted. BEVM took 0.658 of REVM's time in the first 18 pairs and 0.593 in the last 18. Both halves favour BEVM.
- Absolute times move between runs. The same REVM binary took 1.55 ms for the block in #51 and 1.26 ms here. Only paired ratios within a run are comparable.
- Steal time rose by 9 ticks in the REVM run and 73 in the other. Other CPUs were 0.5% and 1.6% busy on average.

The runner names its two sides BEVM and REVM. In [previous.json](previous.json), [timing.log](timing.log) and that run's hashes, the label REVM therefore means the previous Blood engine. The raw files are unchanged. [revm.json](revm.json) holds the REVM run.

## What changed

The [profile](profile.txt) of the previous engine put 31% of user cycles on the block in the scan for jump targets, 22% in the interpreter loop and 10% in Keccak. The scan took 38% of a swap. These are the changes, in commit order. The ratios are candidate time or cycles over the named reference, from the screen described below. The [timings](screen.tsv), [counters](counters.txt) and [profile](profile.txt) call the steps v1 to v7, in the first seven rows' order, and `9b908ce` is `final`.

| Commit | Change | Screen |
|---|---|---|
| `dfa9168` (v1) | Prove a jump target from the 32 bytes before it with one vector comparison | Time against base, block 0.59, swap 0.63, transfer 0.68, ETH 1.00 |
| `ae13dca` (v2) | Update balances without copying code. Move logs. Keep precompiles warm with a flag. Skip frames for empty code. Reset only written slots. Divide by 32-bit digits | Time against base, block 0.58, transfer 0.56, swap 0.53, ETH 0.53 |
| `044eb2a` (v3) | Move the jump notes out of the public `Frame` | No resolvable change |
| `7c15150` (v4) | Remember KECCAK256 of 64-byte inputs in a bounded table | Time against the previous step, block 0.80, swap 0.85, transfer 0.88, ETH 1.03 |
| `8308d78` (v5) | Run PUSH2 and the jump behind it in one step. Compare words inline | Cycles against v4, swap 0.95, others 1.00. **Time, swap 1.102**, ETH 1.034, transfer 0.989, block 0.981 |
| `d857c09` (v6) | Lend operands from the stack instead of copying them | Cycles against v5, 0.96 to 0.99. Not timed against v5 |
| `8a711d3` (v7) | Run KECCAK256, SLOAD and context reads inside the fast loop | Cycles against v6, swap 0.91, transfer 0.95, block 0.98, ETH 1.01. **Time, block 1.019**, others not timed |
| `9b908ce` (final) | Tests, guide and lint | None |

Two public-interface ideas were removed because they broke callers that build a `Frame` or match on `Change`. A heap table of jump targets for each frame gave way to eight fixed entries. A code-analysis cache in `State` was no longer needed. Compiler flags stayed as they were because the build script is frozen. Pooled frame buffers and sharing code between calls were not tried.

Two steps were kept despite a slower median time. For v5 the swap took 1.102× the time of v4 over 9 pairs, with 0.951× the cycles. For v7 the block took 1.019× the time of v6 over 15 pairs, with 0.976× the cycles. The engineer kept both on the cycle counts because times on that VM could not resolve changes of about 5%. The conflict is unresolved, so neither step is shown to save time by itself. The final comparisons cover all the changes together. An earlier step also had a slower row. v2 took 1.083× the time of v1 on the swap, but 0.890× on the block and 0.532× on ETH.

The mapping follows the engineer's progress log and commit order. Only the v7 source was still available to compare, and it matches `8a711d3`.

### The profiling screen

The screen ran on the engineer's own shared VM on CPU 6 with 7 to 16 alternating pairs. It guided the choice of changes and is not a result. The final 16-pair screen gave candidate over base times of 0.381 for the block, 0.523 for the swap, 0.475 for the transfer and 0.479 for ETH. A later 10-pair run gave 0.446, 0.437, 0.573 and 0.429, which shows how noisy that VM was. One 5-round counter reading put `8a711d3` at 1.19 on the block. A 15-round repeat gave 0.976. See the [timings](screen.tsv) and [counters](counters.txt).

Profiling needed `kernel.perf_event_paranoid` lowered from 4 to 1 and `kernel.kptr_restrict` set to 0 on that VM. The original `kptr_restrict` value was not recorded. The host check found 4 and 1 afterwards, the same as on the other two VMs, so the settings match those VMs but an exact restoration of the second cannot be shown.

The profile used a separate build with symbols, not the timed binary. For the base, the two code sections have the same size but different bytes. For v5 and v7 the symbol build's code section is about 15 kB smaller. Treat the percentages as a guide to where time went, not a measurement of the timed program.

## Checks

All checks below ran on `9b908ce` except the jump audit, which ran on `dfa9168` and predates two later edits to the jump code.

| Check | Result |
|---|---|
| [Osaka replay](checks/replay.log) with precompiles | 14,664 of 14,664 cases, 13,849 accepted and 815 invalid. Output byte-identical to the #45 baseline |
| Same replay, other parts | 94 decoding cases, 20 sample cases, 2 planted errors caught and 235 frames matching REVM |
| [Geth v1.17.12](checks/geth.log) under Osaka rules | New BEVM and REVM each match its gas, logs, state root and receipts root on all four workloads |
| [Blood check, lint and tests](checks/blood.log) | 0 lint findings. 364 of 364 tests in the VM engine, native and native `--release` |
| [`verify.sh`](checks/verify.log) with binaries | 265 repository tests ran with 75 skipped. 10 kit tests passed |
| Timing preflight | All engines agree on every receipt and state. The checker refused one extra gas unit in every case |
| Jump audit | A Python transcription of the algorithm agreed with a full decode from byte 0 on 22,386,196 queries over 22,892 codes, at `dfa9168` only. [Summary](checks/jump-audit.md), no raw output kept |

Geth is the independent reference for correctness. It was not timed. The replay lists three known limitations of the REVM adapter from the frozen baseline, and BEVM passes those three cases.

The jump audit does not cover the final code. `044eb2a` and `8308d78` later changed `flow.blood`, and the model was not rerun. The replay, Geth check and engine tests did run on the final code. The audit's model script is not in Git. Its SHA-256 is `8ff7694e4afa7390cee5dcfc61d6d9573099a1454518077f0eaa604d26471a74`.

The hash table hit count and the five deliberate faults are **engineer-reported**. Their scripts and edited sources remain on the engineer's VM, but no output was retained and nobody repeated them independently.

### Failures and missing data

- The host's first baseline `verify.sh` failed because `BEVM_FRAME` pointed to a program that had not been built. It passed after `framebuild`. That failed log was not supplied.
- Of the 75 skips, 66 need the transaction, trie or precompile environment, one needs the frozen corpus, six need benchmark binaries or private raw data, and two need the DvP runner or the hosted harness. The replay covers the decoder, transaction program and precompiles. The hosted harness was not run.
- One of five deliberate faults survived the engineer's tests, as described under limits.
- `verify.sh` did not complete during the documentation checks. A 110 s limit stopped it in the precompile bridge tests. The host reports 82 to 125 s as normal there.
- A second attempt ran each module with a 45 s limit. Only the bridge module timed out. `test_tx_fake` exited 5 because it is a helper with no tests.
- A third attempt ran the 13 bridge tests from the wrong directory. All failed on import, so no test ran.
- A fourth ran them from the root with a 55 s limit. Twelve exited 0, three of those as skips, and `test_answer_limit_is_the_engine_limit` timed out. It had printed ok in the first attempt and passed in the build VM's [log](checks/verify.log). It was not retried.

## Method

The timer covers validation, execution, fees, logs and in-memory commits for a whole sequence. Each batch starts a process, makes one untimed pass, then times N passes from fresh copies of the starting state. REVM analyses bytecode once outside the timer. BEVM checks jump targets and copies called code inside it. The [#51 report](../../workloads/report.md#differences-between-the-builds) lists the build differences. Only its compiler flags and CPU targets are unchanged. Its note that BEVM scans all storage after each transaction no longer applies. `ae13dca` removed that scan, and the engine now resets only slots in the journal.

Both comparisons ran on the VM used for #51, an AMD EPYC guest with 8 vCPUs, pinned to CPU 7. The host CPU model and governor were unavailable. The previous-engine run started at 07:23:58 UTC and took 148.6 s. The REVM run started at 07:26:35 UTC and took 147.0 s. Tests ran on a separate build VM and profiling on a third.

[Toolchain](checks/toolchain.txt) versions were Blood 0.0.21, Clang 18.1.3, rustc 1.97.1, Python 3.12.3 and Linux 7.0.0-44-generic. Workload inputs, checker and REVM binary match #51 by hash. The runner and rule are the versions merged in #51, which differ from its timed versions only in closing metadata files and in a disclosure.

| Program | SHA-256 |
|---|---|
| New BEVM | `313265024c70a6787b290af38f3bfc34500ea69d082d1d539506de9051288e4b` |
| Previous BEVM | `da1aa6067b20b5ac918a40fd416f2725a08e7ae56d8dc7def8a4a7fcebe92619` |
| REVM 43.0.3 | `b3abe5a69a14d7a9db06f59f5417a57a733366b910795bf96d33f01316d115bc` |

The new binary hash was the same on all three VMs. See the [base build log](base.log).

## Reproduce

Start in a full clone on a quiet x86-64-v3 Linux machine with the [native prerequisites](../../../docs/evm-replay.md#prerequisites).

```bash
W=$(mktemp -d)
d=experiments/workloads
git worktree add --detach "$W/old" 1380d7b
git worktree add --detach "$W/new" 9b908ce
(cd "$W/old" && bash $d/blood/build.sh "$W/base" && bash $d/revm/build.sh "$W/rust" && python3 -B $d/fixtures/generate.py "$W/cases")
cd "$W/new"
bash $d/blood/build.sh "$W/engine"
taskset -c 7 python3 -B $d/run.py "$W/engine/bevm-bench" "$W/base/bevm-bench" "$W/cases" "$W/previous"
taskset -c 7 python3 -B $d/run.py "$W/engine/bevm-bench" "$W/rust/revm-bench" "$W/cases" "$W/revm"
bash $d/oracle/run.sh "$W/oracle" "$W/engine/bevm-bench" "$W/rust/revm-bench"
```

The oracle also needs Go and uv. For the replay, follow the [replay guide](../../../docs/evm-replay.md) and set `BASE` to an earlier `full.jsonl` to compare outputs.

## Limits

- **Input reuse.** The hash table holds at most 1,024 rows, 96 KiB for each `State` and its clones. Each timed sequence starts with an empty one. Within the block, 981 of 1,152 lookups hit, as reported by the engineer. The block has 32 users and two tokens, so workloads with less repetition will gain less. In the 10-pair screen the block took 0.446 of base time with the table and 0.519 without it. We did not check whether REVM has an equivalent.
- **Hash collisions.** The engine's maps use an unseeded, noncryptographic hash of `Word`. Someone who chooses keys could aim for its worst case. The previous hash was also unseeded. We did not test hostile load. The Keccak table reads one row for each lookup whatever the input.
- **Fixed storage.** The contracts, accounts and storage slots are fixed and preloaded in memory. Nothing here measures how time grows with state size.
- **Hardware.** The jump check is the engine's first use of `std.simd`. It was run on x86-64 only, and the jump audit did not run native code. arm64 is untested.
- **Scope.** This is in-memory execution of synthetic transactions on one VM. It excludes signature recovery, disk, headers, system calls, withdrawals and trie roots, so it is not a block import time. Memory use and cold starts were not measured. A timing run checks that outputs repeat. Correctness rests on the separate checks above.
- **Test gap.** The engineer reports that one of five deliberate faults survived the committed tests. It compared only half of a hash table row. The code compares both halves. A test that catches the fault exists but is not in `9b908ce`.
- **Embedding.** During a transaction, precompiles no longer appear in the public `warm_accounts` set. `end_transaction` now resets only slots written through `set_slot`, so code that edits the public `storage` map directly must set `original` itself.

## Cost

Through 07:35 UTC on 24 December 2026, #54 used about 98 dedicated Boat VM-minutes, including idle time.

| VM | Minutes, approximate |
|---|---:|
| Development and profiling | 35 |
| Build and validation | 34 |
| Timing, already warm at the start | 29 |
| **Total** | **98** |

No adoption, release or gate decision follows from these results.
