# BEVM and REVM, Blood and Rust: three small comparisons (#45)

24 December 2026 · synthetic inputs only · engine unchanged since [#38](../sprint/report.md) · sign-off **pending**

**Recommendation: keep REVM as the default unless later, planned evidence shows a BEVM advantage.** These comparisons do not show one that would justify adoption. BEVM remains a working prototype and a second implementation to test against.

**The planned speed test was inconclusive.** Neither of its two allowed attempts gave a usable BEVM/REVM ratio. The speed ratios below come from an extra, exploratory comparison on a dedicated VM. It was outside the original plan and no amendment was registered for it. All nine gates stay open.

| Question | Finding | Strength |
|---|---|---|
| Does BEVM run faster than REVM? | **Inconclusive in the planned test.** In the exploratory run, BEVM took about 2.0 times as long on a 1,000-turn loop and less time on three tiny frames | Exploratory. One of four measured runs passed its controls and finished |
| Does Blood catch more mistakes than Rust? | **No difference.** Each compiler rejected the same 4 of 7 planted faults | Seven small faults, one author |
| Do agents work faster in Blood? | **No.** Rust sessions were shorter in all four pairings | One session per cell |
| Which builds faster? | **Rust**, by about 6 times from empty caches | Three rounds, different work |
| Which makes smaller programs? | **Blood**, by about 35% | Same bytes in every build |

## 1. Running EVM code: planned test inconclusive

### Exploratory result, dedicated VM run-02

This is not the result of the planned test. Ratio is BEVM time over REVM time, so **above 1 means BEVM is slower**. There are 50 alternating pairs per case.

| Case | BEVM/REVM | 95% interval | First half, second half | REVM against itself |
|---|---:|---|---|---|
| `sum-squares`, the primary case | **2.04** | 1.89–2.27 | 1.98, 2.24 | 1.016, 0.994–1.047 |
| `exact-42` | 0.51 | 0.48–0.53 | 0.53, 0.50 | 1.003, 0.973–1.009 |
| `short-42` | 0.35 | 0.33–0.36 | 0.36, 0.34 | 1.000, 0.988–1.017 |
| `revert-42` | 0.53 | 0.51–0.54 | 0.53, 0.52 | 1.003, 0.991–1.037 |

- **Tiny frames are not a speed win.** They run a handful of instructions. One possible explanation is setup: REVM analyses the code and reserves a full stack for every frame, and BEVM does not ([S05](../S05/report.md)). This was not tested.
- **Answers were checked.** Every batch returned the expected status, gas and output. A BEVM with one wrong gas cost was refused before each run.

### Every attempt

The [rule](../../experiments/comparison/runtime/RULE.md) was committed first. REVM timed against itself must stay within 0.95–1.05 on all four cases, and every batch must last at least 50 ms. Otherwise BEVM is not timed.

| Machine | Run | Outcome |
|---|---|---|
| Shared, planned | Two starts | Refused, machine busy. After the first, the idle limit for the timed CPU went from 5% to 15%, before any pair was timed |
| Shared, planned | run-01 | **Failed.** `exact-42` and `short-42` were too noisy |
| Shared, planned | run-02 | **Incomplete.** The control passed, then a 150 s operator limit stopped it at pair 47 of 50. No ratio was computed |
| Dedicated, exploratory | [run-01](dedicated-runtime/run-01.json) | **Failed.** `sum-squares` against itself was 0.984, 0.937–0.999, and a batch lasted only 48.5 ms |
| Dedicated, exploratory | [run-02](dedicated-runtime/run-02.json) | **Passed its numerical controls** and finished, with no operator time limit. Source of the table above |

**Caveats on the exploratory run**

- The rule allows two runs and does not mention a second machine. The host added one after the user asked for a quiet VM, with the same commit and binaries. The host confirms it launched at 04:35:20 UTC, before the first measured shared run ended. No amendment was registered, so it cannot replace the planned result or support a gate.
- The loop ratio drifted between halves, single pairs ranged from 1.46 to 3.58, and REVM's own median loop time was 25% higher in the BEVM pairs than in its control. Treat 2.0 as a rough size.
- "Dedicated" means no other jobs in the VM. The physical processor may have been shared.
- This merge and some file reads overlapped the end of the shared run-02 control and the start of its BEVM pairs.

Shared-machine details are in [runtime.md](runtime.md). The two machines are never pooled.

## 2. Catching mistakes

A fee must survive a reverted call, and the call's transfer must not. Both programs had the same planted faults.

| Fault | Blood | Rust |
|---|---|---|
| Nonce changed through the frame | Rejected | Rejected |
| Transaction used while its frame is open | Rejected | Rejected |
| A halt left unhandled | Rejected | Rejected |
| Early return leaves the frame open | Rejected | Rejected |
| Value moved outside the frame | **Compiles, wrong state** | **Compiles, wrong state** |
| REVERT keeps its changes | **Compiles, wrong state** | **Compiles, wrong state** |
| Catch-all arm keeps OutOfGas changes | **Compiles, wrong state** | **Compiles, wrong state** |

All three correct programs per language were accepted. Rust lints also flagged the first and third compiling faults, one through a side effect and one through an opt-in lint. They are not scored. Tests against independent expected states are still needed in both languages. [Details](safety.md).

## 3. Agent work and builds

Claude Opus 5.6 built two small models, transient storage (A) and account warmth (B), then added one command to each. All eight results passed independent hidden tests: 221 and 219 cases for the originals, 199 and 201 for the changes.

| Agent time | A, Blood | A, Rust | B, Blood | B, Rust |
|---|---:|---:|---:|---:|
| Build it | 58.0 s | 38.6 s | 62.0 s | 31.7 s |
| Change it | 19 s | 11 s | 31 s | 10 s |

**Compiler feedback:** the Blood sessions reported no compiler mistakes. One Rust session fixed an unused `mut`. Both Rust sessions corrected an expected value they had worked out by hand.

Build times below are from a fresh dedicated VM, median of three ([dedicated.json](dedicated.json)):

| Release build | A, Blood | A, Rust | B, Blood | B, Rust |
|---|---:|---:|---:|---:|
| Empty caches | 1.972 s | 0.336 s | 1.659 s | 0.264 s |
| Range | 1.462–1.995 | 0.227–1.328 | 1.470–1.894 | 0.236–0.397 |
| Repeat, nothing changed | 0.942 s | 0.307 s | 0.021 s | 0.245 s |
| Stripped bytes | 223,496 | 344,920 | 219,400 | 343,952 |

- **The builds do different work.** Blood also compiles its standard library from an empty store. Rust's arrives compiled. Command-line flags differ too.
- **Repeat builds are not matched.** B in Blood reuses its store. A in Blood makes a new one each time, and the Rust scripts always recompile.
- **Agent times are rough.** Sessions ran in parallel on a busy machine and did different optional work, such as extra random tests or lint. Agents were told not to read each other's files, but shared a user and VM, so nothing prevented it.

[Method, prompts and busy-machine figures](agents.md). For the engine itself, see the [sprint report](../sprint/report.md#building-and-changing-it): `bevm_tx` built in 5.0 s and `bevm-tx` is 497,928 bytes. It has no matched REVM build.

## What this does not show

- Transactions, blocks, state access, throughput, memory use, arm64 or production behaviour. The timings cover single frames through two adapters.
- A language effect on speed. The engines differ in design.
- General Ethereum parity. The [Osaka result](../sprint/report.md) covers one frozen selection and was not rerun here.
- Results from people, or an outside review. The same model wrote the programs, faults and hidden tests.

## Checks

| Check | Result |
|---|---|
| Dedicated results, recomputed from raw pairs at integration | All 600 pairs valid, medians and hashes match |
| Packaging tests on invented data | 6 of 6 pass |
| Judge control tests | 4 of 4 pass |
| Timing contract tests, three times | 6 pass, 3 skipped each time (they need binaries). Their fake noise is a fixed sequence, so it is repeatable |
| Full `verify.sh` and corpus replay on the merged commit | **Not run here.** The host runs them |

**Known slow test.** `test_answer_limit_is_the_engine_limit` replays 1,024 precompile answers. Several `verify.sh` attempts on the busy machine timed out there, and the safety worker's lone retry exceeded 50 s. It passed alone in 68 s, in 54.1 s on a private host with Python 3.14.7 at `0b40106`, and in 38.7 s on a new VM. That suggests load, but the timeouts were not diagnosed.

**Old script.** `experiments/bench/build.sh`, used by S05 and S08, now fails its lint step because it copies only part of `core/`. It is unchanged. Use the runtime build script below.

## Reproduce

After `. "$S/env"` from the [replay setup](../../docs/evm-replay.md), at the repository root:

```bash
bash experiments/comparison/runtime/build.sh /tmp/b45
BENCH_DIR=/tmp/b45 python3 -B experiments/comparison/runtime/test_run.py
taskset -c 7 python3 -B experiments/comparison/runtime/run.py /tmp/b45 /tmp/run45   # quiet machine, about 5 minutes
python3 -B experiments/comparison/safety/check.py /tmp/safety45
```

The build study needs the original programs at `c58c567`. [agents.md](agents.md#reproduce) has its commands.

## Versions, inputs and spend

- **Tools:** Blood 0.0.21 (`ecd70744`), rustc 1.97.1, Clang 18.1.3, x86-64 Ubuntu, Linux 7.0.0-44. REVM v120 `6b2e655b`.
- **Commits:** base `0b40106`, runtime measured at `6a5ba1c`, builds at `c58c567`. Merged workers: guides `c6804ef`, docs `fb76aa0`, pack `c672682`, safety `c5ce970`, study `9450ff6`, runtime `7265c1e`.
- **Binaries timed on both machines:** `bevm-bench` `ba8c890a81a775e7291c87489fdaa9ad414cf7e9083325b49a1216713404db9c`, `revm-bench` `db808b34ef71ea203a868200994b5676c1f6b3863ad892bbe4f0175eb14491f7`.
- **Raw archives, kept by the host in `runs/evm-comparison/`:** `isolated.tgz` `e8c5a61292be3bd064b17350744f6aad73da5b3ca2637d78c5686e931131a71a`, `shared-runtime.tgz` `5f873b27bd43124f5183f60ef8e639d116ea82aea98dbd48f8163c17963b648c`.
- **Spend:** about 22 minutes of wall time from 04:21:09 UTC to this report, on one shared private 8-vCPU VM plus dedicated VMs for the builds and the timing. The runtime worker took about 15 minutes against a 13-minute cap. Tokens and cost are unavailable.

## Next decision

The owners of G0 to G3 decide what follows. If BEVM work continues, first check whether the slower loop repeats and why. Then time whole transactions under a new rule committed in advance, with a dedicated core. A safety claim needs larger faults and an experienced reviewer.
