# A state root from what changed (#139)

27 December 2026 · Blood 0.0.24 · tested code `fa58f9b`

**Question.** Does [`run_block_on_tree`](../../core/bevm_block/run.blood) judge every official block as `run_block` does, and does its work follow what the block changes?

**Answer.** Yes to the first: all 83,611 tests with 103,098 blocks agree. For the second there is a count, and no time yet. With 100 times as many accounts, the same block takes 22% more hashes and 34% more instructions. `run_block` takes 10 times the hashes and 11 times the instructions.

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

## Work for one block

The block and the states are those of the [rule for timing](../../experiments/state-tree/RULE.md): 450 accounts and 500 slots change. [counts.sh](../../experiments/state-tree/counts.sh) counts between the two readings of the clock, so this is what the timer will see and no more. **These are not times.**

| Accounts | Call | Instructions | Hashes | Buffers freed |
|---:|---|---:|---:|---:|
| 10,000 | `run_block` | 1,021,086,576 | 259,386 | 17,305 |
| 10,000 | `run_block_on_tree` | 73,397,753 | 3,863 | 36,234 |
| 100,000 | `run_block` | 1,930,579,290 | 474,244 | 110,833 |
| 100,000 | `run_block_on_tree` | 85,662,704 | 4,281 | 38,745 |
| 1,000,000 | `run_block` | 11,081,686,205 | 2,594,779 | 1,045,000 |
| 1,000,000 | `run_block_on_tree` | 98,410,107 | 4,696 | 41,243 |

The last column counts calls that free a buffer from outside Blood's runtime. They are for what the call needed itself, and with a tree also for the nodes that leave it. What a call gives back is freed after the clock is read. `run_block` hashes eight messages at a time, so its instructions grow less than its hashes would suggest.

## Repeat

Prepare `$S` as in [EVM replay](../../docs/evm-replay.md), source `$S/env` and set `W` to a new folder. Counting takes several minutes and 1.5 GB of memory.

```sh
blood build bevm_block_cli.main --release -o $W/engine
python3 -B adapters/block/score.py $S/blocks --engine $W/engine --out $W/blocks.json
bash experiments/state-tree/build.sh $W/build
bash experiments/state-tree/counts.sh $W/build $W/counts 10000 100000 1000000
```

For the timing, on a machine with nothing else running and in at most ten minutes:

```sh
taskset -c 3 python3 -B experiments/state-tree/run.py $W/build/state-tree $W/times.json
```

Environment: Linux x86-64 VM with 4 CPUs and 15 GB, Valgrind 3.22, EELS `tests@v21.0.3` by the digests of the [block corpus](../block-corpus/report.md).

## Limits

- **Nothing was timed.** Instructions don't show that the nodes of a large tree are rarely in the processor's caches.
- The block program's second state lists every account and slot. So it doesn't cover storage that nobody has read. An earlier private build answered each read from the state before the test, and agreed on all 83,611 tests too.
- **No official test needs that storage to go** when its account is deleted and made again. Only [unit tests](../../core/bevm_block/run_tests.blood) cover it.
- The state of the count is synthetic, and its block has no transactions.

## Next decision

Run the timing. The claim holds if the tree takes less than twice as long on 1,000,000 accounts as on 10,000.
