# #45 · Does current BEVM cost more per frame than the pinned REVM?

> **This is the planned test, and it was inconclusive.** An extra comparison on a dedicated VM was exploratory, with no registered amendment. It does not change this result and is [reported separately](report.md#exploratory-result-dedicated-vm-run-02).

24 December 2026 · base 0b40106 · measured commit 6a5ba1c · [rule](../../experiments/comparison/runtime/RULE.md) · about 15 minutes elapsed, over the 13 minute cap. Reviewer: **pending**.

**Inconclusive. There is no usable BEVM/REVM ratio.** run-01 failed its REVM control. run-02, the one allowed retry, passed the control, but the operator's 150 s time limit killed it at BEVM pair 47 of 50. The rule allows no third run.

## REVM against itself (50 alternating pairs per case, gate 0.95–1.05)

| Case | run-01 ratio, 95% interval | | run-02 ratio, 95% interval | |
|---|---|---|---|---|
| `sum-squares` (primary) | 1.013, 0.984–1.044 | ok | 1.000, 0.960–1.017 | ok |
| `exact-42` | 0.975, **0.940**–1.007 | noisy | 0.984, 0.961–1.017 | ok |
| `short-42` | 1.011, 0.992–**1.058** | noisy | 1.008, 0.990–1.023 | ok |
| `revert-42` | 0.989, 0.956–1.021 | ok | 1.004, 0.985–1.034 | ok |

- run-01 stopped before timing BEVM. run-02 has 188 of 200 BEVM/REVM pairs. [timings.csv](../../experiments/comparison/runtime/timings.csv) keeps them for audit only. No ratio was computed from them.
- Every completed batch matched the expected status, gas and output. The shortest took 64 ms.
- Repeatability: only the control repeated, and its verdict changed between runs. The machine is marginal for this screen.

## Work and setup

- `sum-squares` adds i² for i from 1000 to 1: 48,020 gas, with literals from the closed form and a hand gas count. One gas less is an exception in both engines. The other cases are the frozen S05 frames.
- Unchanged S05 adapters: warm process, one fresh frame per iteration, process start outside the timer. REVM's code analysis and frame setup are inside. BEVM scans for jump targets only at the first jump.
- Blood 0.0.21 and rustc 1.97.1, both x86-64-v3 with overflow checks, glibc malloc. REVM 6b2e655b. 8-vCPU KVM guest, EPYC 9355P, pinned to vCPU 7.
- SHA-256: bevm-bench `ba8c890a81a775e7291c87489fdaa9ad414cf7e9083325b49a1216713404db9c`, revm-bench `db808b34ef71ea203a868200994b5676c1f6b3863ad892bbe4f0175eb14491f7`.
- Raw logs in `~/sprint/runtime45`: run-01 aa `014d8e32d43d817a548a582cac8043f1492c40d20305861867beaf891d572a49`, run-02 aa `81d8112a787730a6fcebde027262c9ee5be524c394e0a444bd7b1fbab80988c5`, run-02 ab `7ca61ac83fb800be31fdbe3ec739ee56b4be050bc7d0a676d21bf651020415ab`.

## Checks and failures

- The tests first failed because `run.py` did not exist, then caught a wrong expected output in the harness. Nine now pass, including both real adapters, five kinds of unequal work and the refusal of a BEVM with a costlier PUSH0.
- Build, workspace check, lint, and native engine and adapter tests pass. The S05 build script now fails at lint because it copies only part of `core/`. It is unchanged. This experiment has its own.
- Two starts were refused because the machine was busy. The idle limit for vCPU 7 was raised from 5% to 15% before any pair was timed, as recorded in the rule. Sandbox services kept the vCPUs 10–30% busy, and run-01 had 745 steal ticks.
- A second REVM build from the same source and flags, by the S05 script, had a different digest (`99694860…`, equal to S05's). The cause is unknown.

## Reproduce

```sh
bash experiments/comparison/runtime/build.sh /tmp/b45                                  # about 75 s
BENCH_DIR=/tmp/b45 python3 -B experiments/comparison/runtime/test_run.py
taskset -c 7 python3 -B experiments/comparison/runtime/run.py /tmp/b45 /tmp/run45      # allow 5 min, set no shorter limit
```

## Next decision

Quote no BEVM/REVM time from these runs. A new attempt needs a new rule, a dedicated core and enough time to finish. Nothing here covers transactions, state, blocks, arm64, language effects or adoption.
