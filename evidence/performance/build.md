# Faster Blood builds (#47)

How much build time can the edit loop save without changing the compiler, the engine or the output? Measured 24 December 2026 at `6c9ff69` (`core` tree `2e8a0c9`), Blood 0.0.21, `--release`, x86-64 Linux. Blood only.

**Give each program its own kept store, and build in two lanes.** All four programs then rebuild after an engine edit in about 1.5 s instead of 11.3 s, with the same bytes.

## Results

Seconds for all four programs (`bevm_tx`, `bevm`, `eth_tx`, `eth_trie`), three samples. [Raw rows](build.tsv).

| Step | Current: one store, in turn | `build.sh` | Ratio |
|---|--:|--:|--:|
| Clean, empty stores | 14.675 (14.056–14.688) | 5.622 (5.483–6.012) | 2.6 |
| Hot path edit, kept stores | 11.285 (10.774–11.950) | 1.455 (1.392–1.456) | 7.8 |
| Edit undone | not timed | 0.459 (0.429–0.489) | |
| No change | not timed | 0.049 (0.034–0.051) | |

Medians, with ranges in brackets. With fresh stores for every build, as in #45, an edit costs the whole clean row.

The edit charges 3 gas for `PUSH0` in `Frame.dispatch`, where EIP-3855 says 2. `bevm` then left 97 of 100 gas instead of 98, and 98 again after the undo. Both flows gave the same programs at every step, and the undo restored these:

| Program | SHA-256 |
|---|---|
| `bevm_tx` | `8963da622bc2a3cbafaa2ad391a63c95c10e02d9773082c9a2721b20707be618` |
| `bevm` | `5aa629348d28353d122ed6e5db3f4596683fc89a58848cdd1f2330e31b113c27` |
| `eth_tx` | `1dfb3b4ed506ac2332f4d95f601f199312db8bccf81a6cb452d7d5786cbc217e` |
| `eth_trie` | `a7e93dba933fefd88a96b9cb380528ed7525efee4c62aa63096e3498e5b8b87c` |

The three that #38 also built have the same hashes there.

## Why

- **A store stays warm only for the last program built in it.** Switching programs repeats 1.6 to 2.2 s of checking, even when every object is cached. This probably explains #38's 2.6 to 3.3 s rebuild after deleting an output. Straight after building the same program, that step took 0.3 s.
- **Blood limits LLVM work across all of a user's builds**, through `/tmp/blood-jobserver-UID`. Programs started together compete for those slots, and `bevm_tx`, the largest, ended up compiling as if on one job.

## Use

```bash
. "$S/env"                                                      # from this checkout's root
bash experiments/performance/build/build.sh OUT_DIR             # all four
bash experiments/performance/build/build.sh OUT_DIR bevm_tx     # one
bash experiments/performance/build/measure.sh NEW_DIR           # one sample and the controls, about 40 s
```

Stores live in `$BLOOD_DB.programs`. The script accepts only these four program names, each once, and checks them before touching a file. It refuses stores that belong to another checkout and a second build in the same one. To start a new checkout warm, copy that directory to its own `$BLOOD_DB.programs` and delete the `checkout` file inside. Tried once at the same commit: all four programs were ready in 0.55 s with the same hashes.

## Stale programs

| Control | Result |
|---|---|
| Type error | **Plain Blood exits 1 but leaves the old program at `-o`.** `build.sh` deletes it. With that line removed, the same control failed with `a stale program survived a failed build` |
| Stores used from another checkout | `build.sh` refuses |
| Edit with the same size and modification time | Blood rebuilt it |
| Output file altered, same size | Blood restored it |
| Every cached object damaged, output deleted | Blood produced the right program |

`measure.sh` runs the first two in every sample. The last three ran once, on plain Blood.

## What did not help

One run each, with profiling on, so compare these only roughly.

| Idea | Result |
|---|---|
| All four at once | 11.2 to 13.7 s clean. Separate object caches, `HOME` or eight slots made no real difference |
| Two lanes with the default four slots | 11.4 s, `bevm_tx` starved |
| More jobs for an edit | 1.2 to 1.4 s for `bevm_tx` with 1, 4 or 8 jobs. LLVM spends about 0.8 s on the one object that changed |
| Fresh store, kept objects | `bevm_tx` 1.2 s, but 2.6 to 2.9 s for each later program in that store |
| `--dev` | 0.55 s for a repeat edit. A different program, so useful for quick feedback only |

Own stores in turn, without lanes, took 10.3 s clean. The Blood daemon and in-memory stores were not tried.

## Limits

- **Building only one program gains nothing.** Plain `blood build` in the prepared env already takes about 1.2 s after an edit if no other program was built in between.
- **`BLOOD_JOBSERVER_SLOTS` is undocumented.** It was found in the 0.0.21 binary. If a later version drops it, clean builds get slower, not wrong.
- **Two lanes use eight jobs.** With fewer than eight CPUs the script uses one lane. On a host shared by several agents, run it under `taskset -c 0-3` to get the same.
- Kept stores are for the edit loop. Release evidence should still come from empty stores, as `replay.sh` and `check.sh` do. Neither was changed.
- "Clean" means empty stores with the compiler and sources already in the system's file cache.
- The timings predate the name check and unique temporary file in `build.sh`.
- One edit, three samples, one host. No full gate, corpus or `blood test` run. `bevm_tx` changed hash with the edit, but only `bevm` was run.
- The stores for four programs take about 150 MB. Growth over many edits was not measured.

Host: dedicated Boat VM, 8 CPUs of an AMD EPYC 9355P, 15 GiB, Ubuntu 24.04.4, Linux 7.0.0-44, Clang 18.1.3, libLLVM 20.1.2, GNU ld 2.42, glibc 2.39. Load was 2 to 3.3. The current flow used the prepared env's `BLOOD_JOBS=4`.

In `build.tsv`, `programs` is the start of a SHA-256 over the four programs' `sha256sum` lines.
