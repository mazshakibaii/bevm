# Rule for timing whole blocks (#125), written before any timed block

**Question.** How long do BEVM (A, Blood) and a program around REVM (B, Rust) take for the same whole Osaka block, from its bytes to a checked result, in memory?

- **Workloads:** `mixed`, `spread` and `large`, one valid block each. [README.md](README.md#workloads) describes them.
- **Parts:** `whole` does everything. `rootless` is the same block without the state root, which only a program that holds the whole state can compute this way.
- **Primary: `mixed whole`.** The other five results are secondary. All six are published whatever they show, and the report puts the three `whole` results side by side.
- **Timed:** reading the bytes of the block and its parent's header, the header rules, signers, system calls, transactions, withdrawals, requests, receipts, the logs bloom, the roots of transactions, receipts and withdrawals, the requests hash, the state root in `whole`, and every comparison with the header.
- **Not timed:** process start, reading JSON, building and copying the state before the block, freeing results, disk, network, consensus and blob data.
- **Batch:** a new process runs one untimed block and then N timed ones, each on a fresh copy of the state. Between two blocks it forgets the hashes it knows and overwrites 16 MiB, outside the timer. Without that REVM's table would know every hash of a block that it has already run.
- **Equal work first:** both programs must give Geth's block hash, gas, receipts, requests, roots and full state for all three blocks, and refuse all 34 planted faults for their own reasons. Both compare every timed block with its header, and compute the last state root of a `rootless` batch outside the timer. Any difference ends the run as `invalid`, with no retry.
- **Machine:** one x86-64-v3 Linux VM with nothing else running, everything pinned to one CPU. For 3 s that CPU must be under 15% busy and the others under 25% on average, within 15 s, or timing does not start.
- **Size:** one N for each part of each workload, shared by both programs, set by a pilot for about 105 ms on the faster one. Every timed batch must last at least 50 ms.
- **Pilot:** each program is sized separately from one block upwards, stopping at the first batch of 10 ms or more, with at most eight batches. The batch time limit grows with each program's own pilot. A batch over its limit makes the run `invalid`.
- **Pairs:** 36 for each of the six results, strictly alternating AB and BA. Each pair index visits all six.
- **Control:** REVM against itself runs first on all six, with the same N and 36 pairs. Every 95% interval must lie inside 0.95 to 1.05 and every batch must meet the floor. Otherwise BEVM is not timed in that run beyond the pilot, and no ratio exists.
- **Statistic:** the median of paired A/B elapsed-time ratios. Its 95% interval comes from 5,000 bootstrap resamples of whole pairs with seed 20261223. Below 1 means BEVM took less time. Medians of each half of the pairs show drift.
- **Retry:** only a failed control allows one repeat of the whole run, pilot included, with the same binaries, inputs and limits. There is no third run. A batch under 50 ms in the A/B stage makes the result `inconclusive` and is not retried, because the ratios have been seen.
- **Valid** means that the control passed, every batch did the checked work and met the floor, and no binary, input or script changed during the run.
- **Records:** no pair is dropped. Raw batches of every run, failed ones included, are kept with hashes of the binaries, inputs, runners and this rule. If the driver is started again, every results directory is reported.
- **Expected:** recovering 258 signers takes much of a small block, and both sides use the C library libsecp256k1 for it. So the ratios should be nearer 1 than those for transactions alone.
- **Meaning:** a `valid` result compares two programs on three synthetic blocks on one VM. It says nothing about real chain traffic, a state of real size, disk, an incremental state root, several CPUs, other forks, arm64, tail latency or memory use. It does not meet the G3 rule and is not an adoption, language or gate result.
