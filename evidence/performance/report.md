# Faster frames in Blood (#47)

24 December 2026 · base `6c9ff69` · timed engine `0c0700b` · old Blood engine against new Blood engine only · sign-off **pending**

**The new engine is clearly faster on four of ten cases, and slower on none in the final runs.** It takes 0.29 times the old time on memory work, 0.48 on branches, 0.67 on token calls with storage and logs, and 0.93 on wide division.

**The primary case, `sum-squares`, ends without a formal claim.** Its ratio was 0.30, 0.26 and 0.31 in three runs. Each time its control, the new engine against itself, passed the planned 1.05 limit (upper ends 1.084, 1.061 and 1.069). The effect is far larger than that noise, but the plan came first.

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

**Every attempt.** [run-01](run-01.json) timed an earlier build (`4ef5f62`). Three controls were noisy and five cases had a batch under 50 ms. It showed tiny frames 10 to 15% slower. Exploration confirmed that and the engine was fixed. The plan was then amended, before any further pair, to use longer batches and 40 pairs. run-02 timed the new binaries, and run-03 is the one repeat the plan allows, for the three noisy cases.

## What was slow, and what changed

The old engine ran every instruction through `Frame.step`. Each word it popped was copied through a result in memory as 2, 14 and 16 bytes and then read back in 8-byte parts. Processors usually stall on that. This comes from reading the compiled code, since hardware counters were not available. Exploration put the loop at 5.5 ns per instruction.

- **A fast loop, [run.blood](../../core/bevm/run.blood).** `run_ahead` keeps the program counter, gas and top word in registers. It executes an instruction only when nothing can go wrong with it, and stops in front of any other. `Frame.step` then runs that one, so every halt, fault, host opcode and trace line has one implementation. `execute`, `execute_in` and `execute_calls` all use it.
- **`pop`** no longer builds that result. PUSH data, MLOAD and CALLDATALOAD read 8 bytes at a time.
- **MUL and EXP** compute only the low 256 bits.
- **The jump table** is decoded up to the furthest target so far, not over the whole code.
- **A frame starts with room for 32 stack words**, 1 KiB. Without it tiny frames took the same time. Its own benefit was not measured.

All bounds and overflow checks stay on. One caught a mistake during this work: PUSH9 on the 8-byte path trapped in an existing test. The price is a file of 373 lines, and the common opcodes now exist twice.

## Correctness

| Check | Result |
|---|---|
| Unit tests, native and VM engine | 344 of 344 on each |
| New tests: the fast loop against stepping, for each opcode at each gas amount, high limbs, stack edges, jumps and memory | 21 pass on both engines |
| Eight planted faults | 8 caught. Two got through the first version of the tests, which were then extended |
| Random frames, old against new, results and every trace step | 68,000 frames from six seeds and 1,484,972 trace lines, all identical |
| The same frames against a [separate interpreter](../../experiments/performance/workloads.py) | 57,735 checked, none wrong. The others stop at a host opcode, use one it lacks or have extreme gas |
| `blood check`, `blood lint` | Clean, 0 findings |
| Release rebuild from the commit | Same bytes as the timed binaries |
| Frozen kit smoke | 235 of 235 |
| Python VM tests, with the **old Blood engine in the REVM slot** | 35 pass. They check literals and old against new, not REVM |

**Not run, because they need an excluded or host-owned part:** anything with REVM or the native precompile helper, the 14,664-case corpus, `verify.sh`, arm64. The corpus is the one to run before merging, since it covers state and transactions far better than `token-calls`.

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

**Not tried:** checking gas and stack once per block, which needs exact gas again at each fault. Fusing common pairs such as PUSH and JUMPI. Sharing jump tables between frames that run the same code. Faster division, which is now the slowest opcode group.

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

Keeping `BLOOD_OBJ_CACHE` for a second checkout saves more than half of a first build, and `--dev` about half of a rebuild. The evidence scripts start empty on purpose and should stay so.

## Limits

- One shared VM whose speed moved by 10 to 30% during the runs. Nothing here says how BEVM compares with REVM. #45 measured that on another machine, so do not combine the ratios.
- `straight` shows that code without repetition gains nothing. A likely cause is mispredicted dispatch, but that was not checked.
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

- **Tools:** Blood 0.0.21 (`ecd70744`), Clang 18, libLLVM 20.1, x86-64 Ubuntu, Linux 7.0.0-44, AMD EPYC 9135 guest with 8 vCPUs.
- **Binaries:** `old-bench` `ba8c890a81a775e7291c87489fdaa9ad414cf7e9083325b49a1216713404db9c`, the same bytes as in #45. `new-bench` `4e69310fbff19fa95549f06d429aa7a47bdddb00fdf45c9ad843976571ad6a00`. The run files have the rest.
- **Spend:** About 43 minutes of wall time against a 30-minute budget, on one 8-vCPU VM. The sandbox agent restarted twice. The likely cause was the separate interpreter here, which could ask for gigabytes of memory before checking gas. It now checks first and runs under a limit. Tokens and cost are unavailable.

## Next decision

Run the state corpus on this branch. If it passes, merge, and leave the release reference as it is until the full validation. Then repeat `sum-squares` on a quieter machine under the same plan before quoting a figure for it.
