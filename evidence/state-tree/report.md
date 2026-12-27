# A state root from what changed (#139)

27 December 2026 · Blood 0.0.24 · tested code `fa58f9b`, timed at `4657e8c`

**Question.** Does [`run_block_on_tree`](../../core/bevm_block/run.blood) judge every official block as `run_block` does, and does its work follow what the block changes?

**Answer.** Yes to both. All 83,611 tests with 103,098 blocks agree. With 100 times as many accounts, the same block takes 1.52 times as long with a tree and 20 times as long with `run_block`. On 1,000,000 accounts the tree takes under 1% of the time.

## The official tests

The [block program](../../standalone/block/cli.blood) runs each block twice: with `run_block` on the whole state, and with `run_block_on_tree` on a state that isn't `complete`. It replies `unsupported` if the two say different things. An accepted block had the state root of its header both ways. CI repeats this on each change to the engine.

| Engine | Tests that pass |
|---|---:|
| This code, all networks | 83,611 of 83,611 |
| Planted: storage on demand starts as an empty trie, Shanghai | 4,154 of 4,628 |
| Planted: a leaf left alone in a branch isn't joined with its parent, Shanghai | 4,618 of 4,628 |

**It costs about twice the instructions,** because everything runs twice. Counted with callgrind on the first 30 tests of each network, with the same replies:

| Network | `run_block` alone | Both | Ratio |
|---|---:|---:|---:|
| Paris | 25,280,632 | 50,768,503 | 2.01 |
| Shanghai | 25,459,032 | 51,092,863 | 2.01 |
| Cancun | 27,668,300 | 56,201,957 | 2.03 |
| Prague | 56,956,646 | 119,989,775 | 2.11 |
| Osaka | 56,666,511 | 119,565,472 | 2.11 |
| Amsterdam | 163,943,650 | 334,512,713 | 2.04 |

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
| 10,000 | `run_block_on_tree` | 73,397,753 | 3,863 | 36,234 |
| 100,000 | `run_block` | 1,930,579,290 | 474,244 | 110,833 |
| 100,000 | `run_block_on_tree` | 85,662,704 | 4,281 | 38,745 |
| 1,000,000 | `run_block` | 11,081,686,205 | 2,594,779 | 1,045,000 |
| 1,000,000 | `run_block_on_tree` | 98,410,107 | 4,696 | 41,243 |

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
- The block program's second state lists every account and slot. So it doesn't cover storage that nobody has read. An earlier private build answered each read from the state before the test, and agreed on all 83,611 tests too.
- **No official test needs that storage to go** when its account is deleted and made again. Only [unit tests](../../core/bevm_block/run_tests.blood) cover it.
- The states are synthetic, and the block has no transactions.

## Next decision

None is open for the claim. A client needs a way to write the tree's new nodes to disk, which is a separate question for the project owners.
