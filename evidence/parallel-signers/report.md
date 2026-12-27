# Signers recovered on several CPUs (#138)

27 December 2026 · Blood 0.0.24 · Rust 1.97.1

**Unfinished: nobody has timed anything yet.** The [rule](../../experiments/parallel-signers/RULE.md) was written first, and the programs are ready.

**Question.** Does a block give the same result if its signers are recovered on several CPUs before it runs, and how long does it then take next to REVM?

**Answer so far.** All 83,611 official block tests give the same bytes as before, with one thread and with four. The work that can be shared is 80% of the instructions of the `mixed` block. What that means in time is open.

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

**Data races.** Blood can build with ThreadSanitizer (`blood build --tsan`, with the runtime of clang 18). It found none with four threads in 450 mixed tests, run three times, in all 2,416 tests of the type 4 transaction from Prague to Amsterdam, in `mixed` and `spread`, and in the 42 blocks above. It does find a race that we planted in a C function called from the same pool. It can't see inside the prebuilt native library. There we read the code instead: `bevm_recover` uses only its arguments and constants, and libsecp256k1 0.2.0 has no writable data at all.

**After the merge with `fc12bfe`** the corpus ran once more, split as CI now does it: Prague with one thread and the other 18 networks with four. All 83,611 tests pass.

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
- **How bad can that get?** `read_ahead` reads at most one transaction for each 12,000 gas of the block's limit, so 5,000 at 60 million. At 0.48 million instructions each, that is 2.4 billion, spread over the CPUs. Type 4 authorities come on top, as many as fit in the bytes of the block. One such transaction could already ask for as many before this change.

## Replay

```bash
blood build bevm_block_cli.main --release -o engine
python3 -B adapters/block/score.py BLOCKS --engine 'env BLOOD_THREADS=4 ./engine' --jobs 2 --out four.json
```

For the times, follow [the steps](../../experiments/parallel-signers/README.md#run).

## Limits

- Nothing here says how much faster a block gets. Memory, caches and the pool can cost time that instructions don't show.
- Only recovery is shared. Execution, roots and hashing stay on one thread, and execution starts when the last signature is done. Reth can overlap the two.
- The race check covers Blood's code and the pool, not the machine code of the native library. If libsecp256k1 changes, its writable data has to be looked at again.
- Everything ran on one Linux x86-64 VM with 4 vCPUs.

**Next decision.** After the timed run: whether the documentation recommends `read_ahead`, and from how many CPUs.
