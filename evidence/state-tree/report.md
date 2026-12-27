# A state root from what changed (#139)

27 December 2026 · Blood 0.0.24 · tested code `da24217`, timed at `4657e8c`

**Question.** Does [`run_block_on_tree`](../../core/bevm_block/run.blood) judge every official block as `run_block` does, and does its work follow what the block changes?

**Answer.** Yes to both. All 83,611 tests with 103,098 blocks agree. With 100 times as many accounts, the same block takes 1.52 times as long with a tree and 20 times as long with `run_block`. On 1,000,000 accounts the tree takes under 1% of the time.

## The official tests

The [block program](../../standalone/block/cli.blood) runs each block twice: with `run_block` on the whole state, and with `run_block_on_tree` on a state on demand. That one starts empty and gets from the state before the test only what the blocks read. The program replies `unsupported` if the two say different things. An accepted block had the state root of its header both ways. CI repeats this on each change to the engine.

| Engine | Tests that pass |
|---|---:|
| This code, all networks | 83,611 of 83,611 |
| Planted: storage on demand starts as an empty trie, Shanghai | 4,154 of 4,628 |
| Planted: a leaf left alone in a branch isn't joined with its parent, Shanghai | 4,618 of 4,628 |

The planted faults were run at `fa58f9b`, where the second state listed everything from the start.

**It costs about twice the instructions,** because everything runs twice. Counted with callgrind on the first 30 tests of each network, with the same replies:

| Network | `run_block` alone | Both | Ratio |
|---|---:|---:|---:|
| Paris | 25,277,008 | 50,966,872 | 2.02 |
| Shanghai | 25,455,628 | 51,295,149 | 2.02 |
| Cancun | 27,664,666 | 56,369,142 | 2.04 |
| Prague | 56,944,518 | 120,396,147 | 2.11 |
| Osaka | 56,662,068 | 120,003,256 | 2.12 |
| Amsterdam | 163,940,015 | 335,057,972 | 2.04 |

## A wrong root that the official tests don't reach

A review found it at `0e15e03`, and `9808f8b` fixes it. Before Cancun a block can delete a contract and make it again with the same code, nonce and balance. The block's access list then has no change for it, so the tree kept its old storage. This needs a state on demand and a slot that nobody read. The right block was refused with `INVALID_STATE_ROOT`, and one with the old storage in its root was accepted. A complete state was right.

An account that the block deleted now counts as changed, whatever the list says. [Tests](../../core/bevm_block/run_tests.blood) run such a block on Paris and Shanghai through the public calls, with the right root and the wrong one. A random run stores, pays, deletes and makes again, and compares both kinds of state with `state_root` of the complete one after every block:

| Fork | Sequences | Blocks | Blocks that delete a contract with storage | Wrong roots |
|---|---:|---:|---:|---:|
| Paris | 1,000 | 20,000 | 3,324 | 0 |
| Shanghai | 1,000 | 20,000 | 3,322 | 0 |
| Cancun | 1,000 | 20,000 | 0, by EIP-6780 | 0 |

One block in four is taken back. The tests in the repository run 4 sequences of 4 blocks on each fork.

## Time for one block

One valid run by the [rule](../../experiments/state-tree/RULE.md), which was fixed before it. Every sample is in [times.json](times.json).

| Accounts | `run_block` | `run_block_on_tree` | Tree against `run_block` |
|---:|---:|---:|---:|
| 10,000 | 79.76 ms | 9.91 ms | 0.125 (0.122 to 0.127) |
| 1,000,000 | 1,594 ms | 14.98 ms | 0.0094 (0.0093 to 0.0095) |

Times are medians of 108 blocks, and ratios are medians of pairs with their 95% interval.

| Comparison | Ratio | 95% interval | Needed |
|---|---:|---|---|
| **Tree, 1,000,000 against 10,000 accounts** | 1.515 | 1.500 to 1.531 | Upper end below 2: **the claim holds** |
| `run_block`, 1,000,000 against 10,000 | 19.97 | 19.92 to 20.03 | – |
| Control, 10,000 | 0.988 | 0.977 to 1.014 | Inside 0.95 to 1.05 |
| Control, 1,000,000 | 1.013 | 0.997 to 1.023 | Inside 0.95 to 1.05 |

The tree takes 1.52 times as long for 1.34 times the instructions. That fits a large tree that is rarely in the processor's caches, but nobody measured the cause.

## Work for one block

The block and the states are those of the [rule for timing](../../experiments/state-tree/RULE.md): 450 accounts and 500 slots change. [counts.sh](../../experiments/state-tree/counts.sh) counts between the two readings of the clock, so this is what the timer sees and no more. **These are not times.**

| Accounts | Call | Instructions | Hashes | Buffers freed |
|---:|---|---:|---:|---:|
| 10,000 | `run_block` | 1,021,086,576 | 259,386 | 17,305 |
| 10,000 | `run_block_on_tree` | 73,396,240 | 3,863 | 36,234 |
| 100,000 | `run_block` | 1,930,579,290 | 474,244 | 110,833 |
| 100,000 | `run_block_on_tree` | 85,661,115 | 4,281 | 38,745 |
| 1,000,000 | `run_block` | 11,081,686,205 | 2,594,779 | 1,045,000 |
| 1,000,000 | `run_block_on_tree` | 98,408,384 | 4,696 | 41,243 |

At `4657e8c`, which was timed, `run_block_on_tree` took 73,397,753, 85,662,704 and 98,410,107 instructions. The fix above changes that by less than 0.003%, and `run_block` not at all. So the times still stand.

The last column counts calls that free a buffer from outside Blood's runtime. They are for what the call needed itself, and with a tree also for the nodes that leave it. What a call gives back is freed after the clock is read. `run_block` hashes eight messages at a time, so it needs fewer instructions for each hash.

## Repeat

Prepare `$S` as in [EVM replay](../../docs/evm-replay.md), source `$S/env` and set `W` to a new folder. Counting takes several minutes and 1.5 GB of memory.

```sh
blood build bevm_block_cli.main --release -o $W/engine
python3 -B adapters/block/score.py $S/blocks --engine $W/engine --out $W/blocks.json
bash experiments/state-tree/build.sh $W/build
bash experiments/state-tree/counts.sh $W/build $W/counts 10000 100000 1000000
```

For the timing, on a machine with nothing else running. It took five minutes:

```sh
taskset -c 3 python3 -B experiments/state-tree/run.py $W/build/state-tree $W/times.json
```

Environment: Linux x86-64 VM with 4 CPUs and 15 GB, Valgrind 3.22, EELS `tests@v21.0.3` by the digests of the [block corpus](../block-corpus/report.md).

## Limits

- **The times are of one synthetic block on one VM, in memory.** They say nothing about real blocks, a state on disk or a state on demand. `StateTree.of` and memory use weren't timed or measured.
- **No official test has the case above.** A build without the fix, whose second state started empty as well, also agreed on all 83,611. Only the unit tests and the random run cover it.
- The states are synthetic, and the block has no transactions.

## Next decision

None is open for the claim. A client needs a way to write the tree's new nodes to disk, which is a separate question for the project owners.
