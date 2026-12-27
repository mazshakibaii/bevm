# Rule for timing a state tree (#139), written before any timed block

**Question.** Does the time of `run_block_on_tree` follow what a block changes, and not the size of the state?

- **Block:** a synthetic Cancun block without transactions. 450 withdrawals change 410 accounts and make 40. The system call at its start changes 500 slots in 50 contracts: 300 get another value, 100 become zero and 100 are new. It has no signature, because that would only add the same time everywhere.
- **States:** 10,000 and 1,000,000 accounts, both complete. In each, 100 of the accounts are contracts with 1,000 slots.
- **Chain:** each process makes 37 such blocks for each state, one on top of the other. The first is not timed.
- **Six cells:** on each state, `whole` is `run_block`, `tree` is `run_block_on_tree`, and `again` is `tree` on a second copy of the same state and tree. All six run each block before any of them runs the next one. The order starts one cell later with each block, and goes backwards for every second one.
- **Primary:** `tree` on 1,000,000 accounts against `tree` on 10,000. **The claim holds if the upper end of its interval is below 2,** for 100 times as many accounts.
- **Secondary:** `whole` on 1,000,000 against 10,000, and `tree` against `whole` on each state. All are published, whatever they show.
- **Timed:** the one call. So it includes reading and checking the block, running it, the roots of its lists, the state root, the comparison with the header, and with a tree also the change of the tree.
- **Not timed:** making the state, the tree and the blocks, copying them, and freeing what a call gives back. Freeing inside the call is timed on both sides: what it needed for itself, and the nodes that leave the tree. `counts.sh` counts both.
- **Equal work:** each call compares its root with the same header. After the last block, outside the timer, all roots must equal a full rebuild. Any difference ends the run as `invalid`.
- **Size:** 3 processes with 36 timed blocks each, so 108 samples for each cell.
- **Statistic:** the median of the 108 ratios of two cells for the same block. Its 95% interval comes from 5,000 bootstrap resamples with seed 20261223. The median of each process shows drift.
- **Control:** `tree` against `again` on each state. Both intervals must lie inside 0.95 to 1.05. Otherwise the run is `inconclusive`.
- **Machine:** one x86-64-v3 Linux VM with nothing else running, pinned to one CPU. For 3 s that CPU must be under 15% busy and the others under 25% on average, within 15 s, or timing does not start.
- **At most ten minutes:** a process that takes longer than 180 s ends the run as `invalid`. There is no second run.
- **Records:** every sample is kept, with hashes of the program, the driver and this rule. No sample is dropped.
- **Expected:** the tree of the large state is deeper and doesn't fit in the processor's caches, so `tree` should take somewhat longer there. A count gives about 1.2 times the hashes. `whole` should take many times as long.
- **Meaning:** a `valid` result is about one synthetic block on one VM. It says nothing about real blocks, a state on disk, state on demand, several CPUs or memory use.
