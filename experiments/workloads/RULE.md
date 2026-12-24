# Rule for the #51 workload timings, written before any timed pair

**Question.** How long do BEVM (A, Blood) and the pinned REVM (B, Rust) take to execute the same synthetic Osaka transactions, warm and in memory?

- **Workloads:** `eth`, `transfer`, `swap` and `block`, each one ordered sequence of type 0 transactions on shared, evolving state. **Primary: `block`.** The other three are secondary. All four are published whatever they show.
- **Timed:** validation, execution, fees, storage, logs and commits for every transaction of a sequence, in order. **Not timed:** process start, parsing, signatures, building the starting state, checking results, trie roots and disk. Each batch is a new process that makes one untimed reference pass, then N timed sequences, each from a fresh copy of the starting state.
- **Equal work first:** before timing, both engines must succeed on every transaction and agree on gas, output, ordered logs and the full state after each one. Both must also pass the independent checker, `fixtures/check.py`, which must refuse the same replies with one gas unit too many. Every later batch, pilots included, must repeat those receipts, that state, the gas total and the requested N. Any mismatch ends the run as `invalid`, with no retry.
- **Machine:** one AMD x86-64 Boat VM with nothing else running, everything pinned to one CPU. For 3 s that CPU must be under 15% busy and the others under 25% on average, within 15 s, or timing does not start.
- **Size:** one N per workload, shared by both engines, set by a pilot for about 105 ms on the faster engine. Every timed batch must last at least 50 ms.
- **Pilot:** each engine is sized separately from one sequence upwards, stopping at the first batch of 10 ms or more, with at most eight batches. A slow engine therefore never runs the fast engine's trial sizes. The batch time limit grows with each engine's own pilot, so a large gap is measured rather than cut off. A batch that still exceeds its limit makes the run `invalid`.
- **Pairs:** 36 per workload, strictly alternating AB and BA. Each pair index visits all four workloads.
- **Control:** REVM against itself runs first on all four, with the same N and 36 pairs. Every 95% interval must lie inside 0.95 to 1.05 and every batch must meet the floor. Otherwise BEVM is not timed in that run beyond the pilot, and no ratio exists.
- **Statistic:** the median of paired A/B elapsed-time ratios. Its 95% interval comes from 5,000 bootstrap resamples of whole pairs with seed 20261223. Below 1 means BEVM took less time. Medians of each half of the pairs show drift.
- **Retry:** only a failed control allows one repeat of the whole run, pilot included, with the same binaries, inputs and limits. There is no third run. A batch under 50 ms in the A/B stage makes the result `inconclusive` and is not retried, because the ratios have been seen.
- **Records:** no pair is dropped. Raw batches of every run, failed ones included, are kept with hashes of the binaries, inputs, runner, checker and this rule. If the driver is started again, every results directory is reported.
- **Meaning:** a `valid` result is a warm, in-memory comparison of two adapters on one VM. It says nothing about cold starts, disk, state roots, signatures, real chain traffic, arm64, tail latency or memory use. It does not meet the G3 rule and is not an adoption, language or gate result.

## Post-run disclosure, added after all timing had finished

Everything above this heading is the text frozen before any timed pair, unchanged. The [original frozen version](https://github.com/mazshakibaii/bevm/blob/46f809e3db182e956d4dd787280e7fd5222dd5ee/experiments/workloads/RULE.md) is in commit `46f809e`. This section changes no threshold, statistic or result.

The timings measure the normal warm path of each adapter, and the two paths handle code differently. REVM analyses each contract's bytecode once per process, outside the timer. The REVM README already said so when the timings ran. BEVM scans for jump destinations lazily in each frame and copies the callee's code on a call, both inside the timer. The ratios therefore include these differences and do not isolate the cost of the interpreter.

Each timed sequence has one clock interval around all its transactions. The `block` workload runs only a block's transactions. Block headers, system calls, withdrawals and requests are excluded.

After the run, `run.py` was changed to close `/proc/stat`, `/proc/cpuinfo` and `/proc/meminfo` after reading them, because its unit tests emitted `ResourceWarning`. Those reads happen outside the measured intervals. The timings used the frozen runner, and nothing was timed again.
