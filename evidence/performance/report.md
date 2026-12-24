# Faster frames in Blood (#47)

**Later validation.** [The direct REVM comparison and full Osaka replay](revm.md) were authorized after the Blood-only study below. With the precompile backend enabled all 14,664 cases passed. On the same VM, the optimized interpreter took 26.3% less time than REVM on the 1,000-turn arithmetic frame. The two studies have different controls and baselines.

24 December 2026 · base `6c9ff69` · timed engine `0c0700b` · old Blood engine against new Blood engine only · sign-off **pending**

How much less time does the new engine take than the one at `6c9ff69`?

**In the final runs the new engine was faster on four of ten frame cases, and no slowdown was resolved.** It took 0.29 times the old time on memory work, 0.48 on branches, 0.67 on token calls with storage and logs, and 0.93 on wide division.

**The primary case, `sum-squares`, is inconclusive.** Its ratio was 0.30, 0.26 and 0.31 in three runs. Each time its control, the new engine against itself, exceeded the planned 1.05 limit (upper ends 1.084, 1.061 and 1.069). The plan allows no claim from such a run, however large the difference looks.

This page covers the engine and its frame timings. The [host checks](host.md) cover the Osaka corpus without the precompile backend and the transaction program. The [build study](build.md) covers faster rebuilds, which are opt-in.

## Timings

New time over old time, so **below 1 is faster**. 40 alternating pairs per case, one pinned vCPU, every batch checked for status, gas and output. The [plan](../../experiments/performance/PLAN.md) was committed before the first pair.

| Case | New/old, 95% interval | New/new control | Finding | Median, old to new |
|---|---|---|---|---|
| `sum-squares`, primary | 0.261, 0.252–0.281 | 0.967–**1.061** | none, noisy | 75.9 to 19.6 µs |
| repeat | 0.309, 0.287–0.331 | 0.992–**1.069** | none, noisy | 82.2 to 25.4 µs |
| `wide`, 256-bit arithmetic | 0.215, 0.207–0.227 | **0.929**–1.008 | none, noisy | 86.6 to 18.1 µs |
| repeat | 0.243, 0.227–0.258 | **0.928**–1.016 | none, noisy | 97.5 to 23.0 µs |
| `memory` | 0.255, 0.247–0.277 | **0.942**–1.015 | none, noisy | 65.7 to 16.4 µs |
| repeat | 0.294, 0.273–0.322 | 0.952–1.027 | **faster** | 71.7 to 21.0 µs |
| `branches` | 0.481, 0.470–0.494 | 0.986–1.045 | **faster** | 87.4 to 41.0 µs |
| `token-calls`, 20 calls | 0.669, 0.660–0.687 | 0.975–1.035 | **faster** | 50.2 to 32.4 µs |
| `division` | 0.932, 0.912–0.945 | 0.997–1.017 | **faster** | 443.6 to 417.9 µs |
| `straight`, 5,000 random steps, no jump | 0.991, 0.964–1.016 | 0.997–1.024 | none | 42.7 to 42.8 µs |
| `exact-42` | 0.984, 0.945–1.005 | 0.966–1.044 | none | 60.5 to 59.9 ns |
| `short-42` | 0.961, 0.936–1.003 | 0.953–1.034 | none | 36.5 to 33.7 ns |
| `revert-42` | 0.979, 0.953–1.015 | 0.961–1.004 | none | 60.9 to 57.9 ns |

Rows marked "repeat" are [run-03](run-03.json). The rest are [run-02](run-02.json).

**Every attempt.** [run-01](run-01.json) timed an earlier build (`4ef5f62`). Five controls left the planned range and five cases had a batch under 50 ms, with `exact-42` and `wide` in both groups. The plan's amendment counts three noisy cases, because the script labels a short batch first. The other two cases were faster, `division` at 0.91 and `straight` at 0.93. The three tiny frames came out at 1.10 to 1.15 times the old time, which run-01 cannot prove. Exploration agreed with it, so the engine was changed. The plan was then amended, before any further pair, to use longer batches and 40 pairs. run-02 timed the new binaries, and run-03 is the one repeat the plan allows, for the three noisy cases.

## What was slow, and what changed

The old engine ran every instruction through `Frame.step`. Its compiled code copied each popped word through a result in memory as 2, 14 and 16 bytes and then read it back in 8-byte parts. Such reads may have to wait for the writes. No hardware counters were read, so this cause is a guess. Exploration put the loop at 5.5 ns per instruction.

- **A fast path, [run.blood](../../core/bevm/run.blood).** `run_ahead` keeps the program counter, gas and top word in registers. It executes an instruction only when nothing can go wrong with it, and stops in front of any other. `Frame.step` then runs that one, so every halt, fault, host opcode and trace line has one implementation. `execute`, `execute_in` and `execute_calls` all use it.
- **`pop`** no longer builds that result. PUSH data, MLOAD and CALLDATALOAD read 8 bytes at a time.
- **MUL and EXP** compute only the low 256 bits.
- **The jump table** is decoded up to the furthest target so far, not over the whole code. This changes the public `Frame`. `scanned` is a new field, and `starts` now marks only the valid JUMPDESTs found so far. See the [notes for callers](build.md#framestarts-and-framescanned).
- **The stack is preallocated** with room for 32 words, 1 KiB per frame. Without it tiny frames took the same time. The separate capacity check below could not establish its benefit.

All bounds and overflow checks stay on. One caught a mistake during this work: PUSH9 on the 8-byte path trapped in an existing test. The price is a file of 373 lines, and the common opcodes now exist twice.

## Correctness

| Check | Result |
|---|---|
| Unit tests here, with the two that `782395b` added | 344 of 344 in VM and in native, and in release native after the merge |
| Unit tests on the [host](host.md), before those two | 342 of 342 in VM, native and release native |
| New tests: 20 compare the fast path with stepping, for each opcode at each gas amount, high limbs, stack edges, jumps and memory. One checks the 256-bit product | 21 pass in VM and in native |
| Eight planted faults | 8 caught. Two got through the first version of the tests, which were then extended |
| Random frames, old against new, final results | 68,000 frames from six seeds, all identical |
| Traces of a fifth of those frames | 1,484,972 lines, all identical. They cover `Frame.step` only, see [Limits](#limits) |
| The same frames against a [separate interpreter](../../experiments/performance/workloads.py) | 57,735 checked, none wrong. The others stop at a host opcode, use one it lacks or have extreme gas |
| `blood check`, `blood lint` | Clean, 0 findings |
| Release rebuild from the commit | Same bytes as the timed binaries |
| Frozen kit smoke | 235 of 235 |
| Python VM tests, with the **old Blood engine in the REVM slot** | 35 pass. They check literals and old against new, not REVM |

**The [host](host.md) also checked this engine, without the precompile backend.** All 14,664 frozen Osaka cases gave the same rows as the old engine. 11,160 pass, 3,504 are unsupported and there were no host errors. In the transaction program `bevm-tx`, one synthetic arithmetic transaction ran 5.13 times as fast as at `6c9ff69`. The storage transaction resolved no difference, and the control of the empty one failed. The 5.13 is for that program and that transaction only. It does not settle `sum-squares`.

The [separate follow-up](revm.md) covers REVM and the backend replay. These measurements cover x86-64 only. [Boat CI on `cf9dc0feb237c415dea5136945c1c41aff97a81d`](https://github.com/mazshakibaii/bevm/actions/runs/51522902873) passed `bash tools/ci/verify.sh` and the pinned Blood check.

### Independent gas check after timing

The original `token-calls` expectation came from the old engine. A separate count of the successful path through [the assembled code](../../experiments/performance/workloads.py) confirms 81,990 gas used and 118,010 left from 200,000. It checks the value after the experiment and leaves the original plan intact.

- The root spends 29 before the loop, 15 to expand memory to five words, 61 per iteration excluding CALL, and 6 to return. The first call costs 2,600 for account access, then 19 cost 100 each. No value is sent.
- Each child pays 2,070 before storage and expansion. Count one JUMPDEST, 13 operations at 2, 51 at 3, five JUMPI at 10, two 64-byte KECCAK256 at 42, and one 32-byte LOG3 at 1,756. Its two words of memory cost another 6.
- The first two cold loads cost 2,100 each. Updating the nonzero balance costs 2,900, and the zero-to-nonzero write costs 20,000. Each of the next 19 calls pays 100 apiece for two warm reads and two dirty writes.

```text
29 + 15 + 20*61 + 6 + 2600 + 19*100 + 20*(2070+6)
+ 2*2100 + 2900 + 20000 + 19*400 = 81990
```

## Ideas that did not make it

Exploration on a noisy VM, so rough. Fastest run of the loop in µs, against 72 to 80 for the old engine.

| Idea | Outcome |
|---|---|
| Keep the top word in memory too | 23.5 against 19.4. Simpler, but slower |
| Handlers return one of three states | 25.0 against 18.7. Every handler then met at one extra test |
| Pass the top word straight to a helper that is not inlined | 53. Lending one field keeps all registers in memory |
| Stack and registers in one struct, with a plain `push` | 47, for the same reason. The stack is now a separate local |
| `Vec.try_push` | As fast, but the VM engine refuses it, and with it 171 of 329 tests |
| Force limbs into general registers with `black_box` | No measurable gain |
| Start with 0, 4 or 16 stack words | No difference on tiny frames |

**Not tried:** checking gas and stack once per block, which needs exact gas again at each fault. Fusing common pairs such as PUSH and JUMPI. Sharing jump tables between frames that run the same code. Faster division, the slowest case timed here.

**Capacity check after selection.** On the saved `4ef5f62` binaries with only `STACK_START` varied, compare 32 words against zero for 1, 32 and 64 PUSH0s followed by STOP, with exactly 2 gas per push. CPU 7, 5,000 warmups, pilot target 90 ms, 30 alternating pairs after 30 zero-against-zero pairs. The 32/zero ratios were 1.039, 0.726 and 0.883. The A/A intervals were [0.9935, 1.0585], [0.9404, 1.0131] and [0.9730, 1.0182], respectively. The first two controls were noisy and the last case had a batch under 50 ms. **No finding.** The 1 KiB reservation remains a cost. No tuning followed this check.

Private `runs/blood-performance/variants47.tgz` (SHA-256 `9c4e74b61f3a3adb8c2397c0d8886d289d07c3e811f5e006ba72530bd1356900`) contains the capacity driver, raw pairs, binary hashes and surviving exploratory loop sources. Its first preflight stopped before measuring pairs because the driver gave a directory as a log path. With the saved variants under `~/sprint/work47`, run `taskset -c 7 python3 -B ~/sprint/work47/stack47.py` from the checkout with a fresh output directory. The earlier exploration did not retain every intermediate patch or raw observation. Its single figures are diagnostic only.

## Building

Release build of the bench program, median of three with a wide spread, so old and new cannot be told apart.

| | Old | New |
|---|---:|---:|
| Empty store and caches | 2.60 s | 2.29 s |
| Nothing changed | 0.01 s | 0.01 s |
| One line changed | 1.69 s | 1.44 s |
| One line changed, `--dev` | 0.83 s | 0.78 s |
| New store, object cache kept | 0.90 s | 0.93 s |
| Program size | 354,568 | 362,760 bytes |

Keeping `BLOOD_OBJ_CACHE` with a new store saves more than half of a first build, and `--dev` about half of a rebuild. To rebuild all four programs after each edit, see the [build study](build.md), which was timed on the old engine. The evidence scripts start empty on purpose and should stay so.

## Limits

- **Traces.** `--trace` runs `Frame.step` for every instruction and never enters the fast path. So equal traces, here and in the host's frames, only show that `Frame.step` still behaves as before. On random frames the fast path is compared by status, gas left and output. The new tests also compare its program counter, gas, stack and memory, but only on their own code.
- **Partial corpus.** 3,504 of the 14,664 cases stop as unsupported without the precompile backend and are not passes. Equal rows show no regression in what ran. They are not a new parity result.
- **Noise.** The frame runs used one shared VM whose speed moved by 10 to 30%. `sum-squares` and `wide` never had a clean control. Nothing here says how BEVM compares with REVM. #45 measured that on another machine, so do not combine the ratios.
- `straight` is one random program. The final run resolved no difference on it, and run-01 had the earlier build at 0.93. Neither says how other code without repetition behaves, and the cause was not checked.
- `token-calls` is one small synthetic contract. Its expected gas left comes from the old engine. Its output follows from the contract.
- The author wrote the engine, the tests and the separate interpreter.

## Reproduce

```bash
bash experiments/performance/build.sh /tmp/b47
python3 -B experiments/performance/differential.py /tmp/b47 10000 5
taskset -c 7 python3 -B experiments/performance/measure.py /tmp/b47 /tmp/run.json   # idle machine, 3 minutes
python3 -B experiments/performance/build_times.py /tmp/b47 /tmp/times47
python3 -B parity/tools/parity.py smoke -- /tmp/b47/new-frame
```

- **Tools:** Blood 0.0.21 (`ecd70744`), Clang 18.1.3, GNU ld 2.42, libLLVM 20.1.2, glibc 2.39, x86-64 Ubuntu 24.04, Linux 7.0.0-44, AMD EPYC 9135 guest with 8 vCPUs.
- **Binaries:** `old-bench` `ba8c890a81a775e7291c87489fdaa9ad414cf7e9083325b49a1216713404db9c`, the same bytes as in #45. `new-bench` `4e69310fbff19fa95549f06d429aa7a47bdddb00fdf45c9ad843976571ad6a00`. The run files have the rest.
- **Spend:** About 43 minutes of wall time to the first version of this report, against a 30-minute budget, on one 8-vCPU VM. The time over went to timing controls, review and integration. The final merge and its review took about 15 minutes more. The host and build work is not included. The sandbox agent restarted twice. The likely cause was the separate interpreter here, which could ask for gigabytes of memory before checking gas. It now checks first and runs under a limit. Tokens and cost are unavailable.

## Next decision

The [host follow-up](revm.md) completed the backend replay. Keep the existing release reference. Before any adoption decision, measure representative blocks and the cost of maintaining two paths for common opcodes. The Blood-only arithmetic timing plan has no attempts left.
