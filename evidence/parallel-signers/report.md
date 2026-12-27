# Signers recovered on several CPUs (#138)

27 December 2026 · Blood 0.0.24 · Rust 1.97.1

**Question.** Does a block give the same result if its signers are recovered on several CPUs before it runs, and how long does it then take next to REVM?

**Answer.** The result is the same, and the block takes much less time. On four CPUs `mixed` took 5.10 ms, where it took 11.76 ms on one. **But BEVM stays behind REVM on that block, because REVM's program gains about as much.** With four CPUs each, BEVM took 1.066 times as long, with a wide 95% interval of 1.015 to 1.116. The price is the block that its first transaction spoils: refusing it took 0.15 ms on one CPU, 5.3 ms on two and 3.1 ms on four.

**These programs have the old signature library,** libsecp256k1 0.2.0. BEVM now links 0.4.1, which has [a report of its own](../signer-recovery/report.md) for one CPU. **Nobody timed two or four CPUs with it,** and the figures of the two reports can't be combined.

## Times

By the [rule](../../experiments/parallel-signers/RULE.md), which was fixed before any of the code. All three runs were `valid` on the first attempt. A ratio is BEVM's time over REVM's, the median of 36 pairs, and over 1 means that BEVM took longer. Times are medians for one whole block, with its state root.

| Block | CPUs | BEVM | REVM | BEVM / REVM | 95% interval |
|---|---:|---:|---:|---:|---:|
| **`mixed`**, the primary result | **4** | **5.10 ms** | **4.72 ms** | **1.066** | **1.015–1.116** |
| `mixed` | 2 | 6.94 ms | 6.57 ms | 1.058 | 1.053–1.070 |
| `mixed` | 1 | 11.76 ms | 10.93 ms | 1.076 | 1.074–1.078 |
| `spread` | 4 | 7.93 ms | 8.53 ms | 0.923 | 0.894–0.941 |
| `spread` | 2 | 9.82 ms | 10.00 ms | 0.976 | 0.971–1.001 |
| `spread` | 1 | 14.51 ms | 14.41 ms | 1.007 | 1.003–1.009 |

- **On `mixed` BEVM is slower at every count of CPUs.** All three intervals lie above 1.
- **On `spread` BEVM is faster only with four CPUs.** With two the interval includes 1, so that is no clear lead. With one it is slightly slower.
- **The primary interval is wide because BEVM's times scatter with four CPUs.** The middle half of its batches on `mixed` lies between 4.67 and 5.35 ms for a block, and REVM's between 4.65 and 4.78 ms. BEVM was the faster one in 11 of the 36 pairs. The ratio was 1.105 in the first 18 pairs and 1.042 in the last 18. We don't know why.
- **With two CPUs too, single batches of BEVM are far off,** up to 1.28 times REVM's on `spread`. No pair was dropped.

### What more CPUs give each program

The rule compares the two programs within a run, not one run with another. So these shares come from medians of three separate runs, and they have no interval:

| Block | CPUs | BEVM, share of its time on one | REVM, share of its time on one | Expected by the rule |
|---|---:|---:|---:|---:|
| `mixed` | 2 | 59% | 60% | 60% |
| `mixed` | 4 | 43% | 43% | 40% |
| `spread` | 2 | 68% | 69% | |
| `spread` | 4 | 55% | 59% | |

That both gain, and roughly how much, is far beyond the noise: within a run, REVM's own median moved by up to 6% between the control and the comparison. Which of the two gains more, these files can't say. The rule also expected the ratio to stay near the one on one CPU. On `mixed` it did. On `spread` it fell from 1.007 to 0.923, which we can't explain.

### One CPU, before and after

With one CPU the program recovers each signer at its turn, as before. The run on one CPU also compared it with the program before this change (`fc12bfe`):

| Block | After / before | 95% interval |
|---|---:|---:|
| `mixed` | 0.996 | 0.995–1.000 |
| `spread` | 0.995 | 0.994–0.998 |

BEVM would count as slower if a whole interval were over 1. Neither is, so one CPU lost nothing. A gain of half a percent is no claim either: nothing in the change should make one CPU faster.

### What an invalid block costs

Medians for refusing one block, with the quartiles in brackets, from 36 pairs of batches of 20. By the rule they get no ratio and no claim about which program is faster.

| Block | CPUs | BEVM | REVM |
|---|---:|---:|---:|
| `early`: the nonce of the first transaction is too high | 1 | 0.154 ms (0.152–0.156) | 0.183 ms (0.181–0.186) |
| | 2 | 5.33 ms (5.26–5.39) | 4.64 ms (4.61–4.67) |
| | 4 | 3.12 ms (2.92–3.64) | 2.75 ms (2.68–2.83) |
| `header`: a wrong base fee | 1 | 0.061 ms (0.060–0.063) | 0.077 ms (0.075–0.079) |
| | 2 | 0.092 ms (0.091–0.094) | 0.077 ms (0.076–0.080) |
| | 4 | 0.096 ms (0.093–0.099) | 0.082 ms (0.078–0.085) |

- **`early` costs all signatures of the block with more than one CPU, in both programs.** On one CPU it costs one signature. That is what recovering ahead means, and REVM's program was built to do the same.
- **`header` costs no signature.** BEVM still takes about 0.03 ms more with several CPUs, because it reads the block twice.

### Controls

REVM against itself, which must stay within 0.95 to 1.05:

| Block | 1 CPU | 2 CPUs | 4 CPUs |
|---|---:|---:|---:|
| `mixed` | 0.999–1.002 | 1.000–1.006 | 0.995–1.007 |
| `spread` | 0.999–1.003 | 0.999–1.008 | 0.996–1.008 |

The shortest batch was 101.5 ms, over the 50 ms floor. Steal time rose by 7, 4 and 5 ticks in runs of 9, 13 and 19 minutes, without the refusals.

## Same results

| Check | Threads | Result |
|---|---|---|
| All 83,611 [official block tests](../block-parity/report.md), commit `e38b57b` | 1 | All pass. Each of the 1,317 answers of the engine has the bytes of the engine before the change (`a5a0fa9`) |
| The same | 4, three times | The same |
| 42 blocks with one or two wrong transactions, made from `mixed`: a signature without a signer, a wrong nonce, or a type 4 transaction with three authorities and no money. They are in the first two, the middle two and the last places | 1, 2, 4 and 7 | The first fault gives the name, every time |
| The same 42 and the 34 [planted faults](../../experiments/blocks/README.md#equal-work), in the programs for the timed run | 1 and 4 | BEVM and the REVM program both name the first |
| 25 pairs of faults in small blocks, in [run_tests.blood](../../core/bevm_block/run_tests.blood). There the reader answers the later transactions first | 4 fibers of the interpreter | The first fault gives the name |
| No thread can start, because the system allows none | 4 asked for | The same bytes on 60 tests |

In the first row the program recovers each signer at its turn, as it did before.

**Data races.** Blood can build with ThreadSanitizer (`blood build --tsan`, with the runtime of clang 18). It found none with four threads in 450 mixed tests, run three times, in all 2,416 tests of the type 4 transaction from Prague to Amsterdam, in `mixed` and `spread`, and in the 42 blocks above. It does find a race that we planted in a C function called from the same pool. It can't see inside the prebuilt native library. There we read the code instead: `bevm_recover` uses only its arguments and constants. The only writable data of libsecp256k1 are two pointers to constant contexts, which its code only reads. That holds for 0.2.0 and, in the archive that BEVM links now, for 0.4.1. ThreadSanitizer ran before the change of the library.

**After the merge with `fc12bfe`** the corpus ran once more, split as CI did then: Prague with one thread and the other 18 networks with four. All 83,611 tests pass.

**With the state tree and libsecp256k1 0.4.1,** from `d99d4e0`, the block program also runs every block with [a state tree](../../docs/adr/0018-state-tree.md) on state on demand, and there too it reads the signers ahead if it has several threads. A block for which the two runs differ counts as `unsupported`. All 83,611 tests pass at `71264ea`, once with one thread and once with four. That covers `run_block` and `run_block_on_tree`, and with the second `run_block_on_demand`, which it calls.

**What the clock covers.** The rule leaves freeing out of the timed part. A first version of our programs freed the result and the state of a BEVM block before the second reading of the clock. That is repaired. On one CPU a round for `mixed` now frees 390 times between the two readings, like the program without this change, where it was 1,065. With four threads it was 1,528 and is 748, and the rest is what reading ahead itself uses. The REVM program holds both until after the clock, which we read in its source and didn't count.

## Work

Instructions of the whole block program for one block, counted with Valgrind 3 over all threads, at `e38b57b`. **These are not times.** They include reading the test and writing the state, which is the same in each column.

| Block | Before | 1 thread | 2 threads | 4 threads |
|---|---:|---:|---:|---:|
| `mixed`, valid, 258 transactions | 148.34 M | 148.44 M | 149.74 M | 149.78 M |
| `spread`, valid, 258 transactions | 211.66 M | 211.78 M | 213.63 M | 213.68 M |
| `mixed`, but the first nonce is wrong | 4.07 M | 4.15 M | 127.18 M | 127.23 M |
| `mixed`, but the base fee is wrong | 3.54 M | 3.62 M | 4.10 M | 4.10 M |

- **One thread costs nothing new for each block.** The 0.08 million more is the program asking once how many CPUs it has. A caller of `run_block` alone doesn't have that either.
- **Reading ahead adds about 1%:** the block is read twice, and each transaction is copied once.
- **A block that its first transaction spoils now costs all its signatures,** 123 million instructions here where it cost one. A block with a wrong header costs none, because the header is checked first.
- **How bad can that get?** `ahead_work` gives at most one transaction for each 12,000 gas of the block's limit, so 5,000 at 60 million. At 0.48 million instructions each, that is 2.4 billion, spread over the CPUs. Type 4 authorities come on top, as many as fit in the bytes of the block. One such transaction could already ask for as many before this change.

## Replay

```bash
blood build bevm_block_cli.main --release -o engine
python3 -B adapters/block/score.py BLOCKS --engine 'env BLOOD_THREADS=4 ./engine' --jobs 2 --out four.json
```

For the times, check out `f64559c` and follow [the steps](../../experiments/parallel-signers/README.md#run).

## Inputs of the timed runs

- Both programs and the script are from `f64559c`, and `before` is from `fc12bfe`. One Linux x86-64 cloud VM with 4 vCPUs of an Intel Xeon, kernel 6.18.44, on 27 December 2026 from 13:03 to 14:15 UTC, one run after the other.
- `bevm` `9a8941f12788da00947d798f2d7012a7b2b275504ca9db57b60df6516b2aeb59`
- `revm` `fa53fe1e667e5831d3062114794771ff5d30ec06223b6c90e4219cfea434a976`
- `before` `b9e7001f10284476c5f9a9927cfcd7ba8a30ee8eb03d54e41945307e1d60f445`
- Every batch and the hashes of the inputs are in [cpus-1.json](cpus-1.json), [cpus-2.json](cpus-2.json) and [cpus-4.json](cpus-4.json), with the output of the script in the `.log` beside each. The runs with 2 and 4 CPUs also say `cpu3` in them. That is a label for the last CPU, and `cpus` has the count. These are all the runs that were made.

## Limits

- Two synthetic blocks in memory on one VM with 4 vCPUs, of which two can share a physical core without the VM showing it. Nothing is said about more CPUs, real chain traffic, tail latency, memory use or arm64.
- The timed engine is `f64559c`. The archive with libsecp256k1 0.4.1 came later, and so did code on demand. Neither was timed with several CPUs.
- The timed programs called `read_ahead`, which was then in `bevm_block` and started the threads. Since then the program starts them, with `ahead_work` and `AheadWork.read`, and passes the reads in `ChainContext.ahead`. The recovery is the same, with one more copy of the bytes of each transaction, and it wasn't timed again.
- Only recovery is shared. Execution, roots and hashing stay on one thread, and execution starts when the last signature is done. Reth can overlap the two.
- The race check covers Blood's code and the pool, not the machine code of the native library. If libsecp256k1 changes, its writable data has to be looked at again.

**Next decision.** For the owner: whether the documentation recommends reading ahead, although a block that is spoilt early then costs milliseconds, and whether to time two and four CPUs again with libsecp256k1 0.4.1.
