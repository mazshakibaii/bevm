# Rule for memory use and the slowest blocks (#141), written before any measurement

**Questions.** How much memory do BEVM (Blood) and a program around REVM (Rust) need at most for a whole block? And how much longer than usual do their slowest blocks take?

- **Programs:** those of [`experiments/blocks`](../blocks/README.md), built from the same sources with [samples.patch](samples.patch). The patch prints the time of each block instead of their sum, adds the two memory modes below, and lets BEVM's program run an Amsterdam block. It changes nothing inside the timer.
- **Workloads:** `mixed`, `spread` and `large` of [`experiments/blocks`](../blocks/README.md#workloads), always with the state root. `reads` is new: an Amsterdam block of eight transactions that each read the balance of the same 4,000 accounts, each with 24 KB of code. The REVM program knows only Osaka. If it refuses `reads`, that is shown and BEVM stands alone there.
- **Equal work first:** both programs must give Geth's block hash, gas, receipts, requests, roots and full state for the three Osaka blocks and refuse the 34 planted faults, as in `experiments/blocks`. BEVM must give the same for `reads`. Every later block is compared with its header, and its gas and hash with Geth's. Any difference ends the run as `invalid`.

## Primary figures

- **Memory:** the median peak of BEVM for one `reads` block.
- **Time:** the 99th percentile of BEVM divided by that of REVM on `mixed`.

All others are secondary. Everything is published whatever it shows.

## Memory

- **Peak** is the largest resident memory of the process, as Linux reports it when the process ends (`ru_maxrss`).
- **Two modes.** `load` reads the input, builds the state and stops. `once` does the same and then runs the block once on that state, without a copy. Both make Linux forget the peak just before that point, which is that of reading JSON. So `load` is what the process holds before a block, and `once` minus `load` is what the block adds. The JSON itself stays in memory in both, which is 188 MB for `reads`.
- **Runs:** 7 of each program, mode and workload, in turns, each a new process. Four are started by a short name such as `./bevm-blocks` and three by one of over 64 letters, because a program copies its name and that can move everything after it in memory. The report gives the median, the smallest and the largest.
- **Control:** Linux starts a program's peak at that of the process that started it. So [a small C program](starter.c) starts each one, and `/bin/true` started the same way must stay under 2 MB. Otherwise the memory figures are `invalid`.
- **The old figures:** 1,171 MB and 671 MB came from the block test program on commits `e7f5417` and `59df70e`, built with Blood 0.0.22, one run each. They include reading the JSON. The same two programs run `reads` 7 times, and also `refused`: the same block with a header that says that no gas was used, as in the old measurement. An old figure counts as repeated if it lies between the smallest and the largest peak for `refused`, give or take 1%.
- Other work on the machine doesn't change a peak, so this part needs no quiet machine.

**Changed after a first run of the memory part and before any timing,** because that run showed flaws in the measurement. The report has its figures too.

| First | Now | Why |
|---|---|---|
| The peak included reading the JSON | It starts after that | The peak of `load` was that of reading, so nobody could tell what the block adds |
| A small Python process started each program, under 16 MB | A C program, under 2 MB | Its own 6.2 MB hid the memory of `mixed` |
| Every run had the same name | Short and long names | One old program takes 671 MB by a short name and 734 MB by a long one |
| The old programs ran only `reads`, and a figure within 5% counted | Also `refused`, and the range counts | The old block was refused for its gas, before its roots |

**Corrected on 27 December 2026, in review after both timed runs.** "671 MB by a short name and 734 MB by a long one" is too simple. On the old block that program took 671 MB by names of 6, 40, 80, 110 and 150 letters, and 734 MB by names of 55 and 64. So only some lengths do it. The runs stay as they were: a short name and one of over 64 letters.

## Times

- **One sample is one block:** what `experiments/blocks` times for `whole`, but never averaged.
- **Size: 2,000 blocks for each program and workload,** in 10 processes of 200. Each process first runs one block that is not timed. Before each timed block it does the fixed work below and copies the state, outside the timer. Between those two, REVM's program also replaces what its table of recent hashes knows.
- **Why 2,000.** Of n independent blocks, n/100 are expected to be slower than the true 99th percentile, with a standard deviation of √(n × 0.01 × 0.99).

  | Blocks | Expected slower | Chance of none | In 95% of runs, the value found lies between the true percentiles |
  |---:|---:|---:|---|
  | 100 | 1 | 37% | 94.6 and 99.97 |
  | 299 | 3 | 5% | |
  | 500 | 5 ± 2.2 | 0.7% | 97.7 and 99.7 |
  | 1,000 | 10 ± 3.1 | 0.004% | 98.2 and 99.5 |
  | **2,000** | **20 ± 4.4** | **0** | **98.5 and 99.4** |

  With 299 blocks a run has only just seen one slow block. With 2,000 the value rests on 20 slower ones. Blocks of one process are not independent, so the intervals below resample whole processes. 2,000 blocks say nothing about a 99.9th percentile, and the slowest one is a single event.
- **Why 200 in a process:** something that happens once in each process is then 0.5% of the samples and can't be the 99th percentile alone.
- **Order:** each of the 10 rounds visits every workload. Even rounds start with BEVM, odd ones with REVM.
- **Figures:** median, 95th and 99th percentile and the slowest. A percentile p is the value at place ⌈p × n⌉ in rising order, with no interpolation. The 95% intervals come from 5,000 bootstrap resamples of whole processes with seed 20261223.

**Added on 27 December 2026, found in review after both timed runs.** The interval of a ratio takes the two programs' draws in pairs, and both use the same seed. So each pair holds the same rounds of both programs. No figure or verdict changed. [The report](../../evidence/tail/report.md#the-second-timed-run) shows the second run's 99th percentile with rounds drawn independently.

**Pauses of the machine** are told apart from the program's in two ways:

1. **Fixed work.** Between two blocks both programs make the same hashes and write each into the same place of 16 MiB of their own, four times over. Each quarter is always the same amount of work: 131,072 hashes and 16 MiB. A test in each program compares what was written with a number that plain Python worked out. The amount was chosen to last about as long as a block of `large`, and a longer piece meets more pauses, not fewer. So its spread is that of the machine. The report puts its 99th percentile over its median beside that of the blocks. The first round of each process is left out, because its memory is new. This work rarely waits for memory, so it shows pauses, and says little about memory that other machines on the same host slow down.
2. **Position.** The n-th block of a process does the same work in all 10 processes. A pause of the program, such as a table that grows, comes back at the same n. A pause of the machine doesn't. So the median over the 10 processes for each n is the program without the machine. Of the 20 blocks above the 99th percentile, those whose n has a median above the 95th percentile of all blocks count as the program's, and the rest as chance or the machine.

No sample is dropped for either reason.

- **Control:** REVM against itself, its five even processes against its five odd ones, on `mixed`, `spread` and `large`. The medians may differ by at most 5% and the 99th percentiles by at most 10%. The fixed work of every program and workload must have a 99th percentile of at most 1.05 times its median. If any of these fails, the times are `inconclusive`.
- **Machine:** one x86-64-v3 Linux VM with nothing else running, everything pinned to one CPU. For 3 s that CPU must be under 15% busy and the others under 25% on average, within 15 s, or timing does not start. The others must also stay under 10% on average for the whole timed part, or the times are `inconclusive`. Stolen time is recorded.

**Changed on 27 December 2026, after a full timed run whose ratios had been seen.** That run is [in the report](../../evidence/tail/report.md#the-first-timed-run-inconclusive) with all its samples.

- **What it showed:** `inconclusive`. REVM's fixed work had a 99th percentile of 1.060, 1.085 and 1.095 times its median on `mixed`, `spread` and `large`, and 1.05 is allowed. BEVM's had at most 1.028. The primary ratio of that run was 0.973, in BEVM's favour, and so were the other ratios of a 99th percentile.
- **The fault:** the two fixed works were not the same. REVM's was the emptying of its table of recent hashes. The table locks a place for each hash, and that waits for memory, so the time followed the speed of the memory. [Two short experiments](../../evidence/tail/report.md#why-the-control-failed) show it.
- **The change:** REVM's program now times the same hashes and writes as BEVM's, without the table. After that it empties the table as before, but nobody times it.
- **What stays:** the limit of 1.05, every other control, the number of blocks, the figures and the verdicts.
- **Why it can't favour either engine:** the fixed work is in no block's time and in no ratio. It only decides whether the ratios count. BEVM's program is the same file, byte for byte. In REVM's, everything from the emptying of the table to the end of the block's timer has the same source. It was compiled again, which can move its speed a little either way.
- **What it does do:** it makes a `valid` second run more likely, and whoever changed it knew which engine the first run favoured. So both runs are reported in full, whatever the second one shows.

## Verdict

- **`invalid`:** wrong work, a failed or late process (20 minutes), a time that doesn't fit in its process, a failed memory control, or a binary, input or script that changed during the run.
- **`inconclusive`:** a failed control of the times, or other work on the machine. The memory figures still stand.
- **`valid`:** everything else.
- **Retry:** none by the driver, because the control and the result come from the same samples. If someone starts it again, every results directory is reported.
- **Records:** every sample and every peak is kept, with hashes of the binaries, inputs, scripts and this rule.
- **Meaning:** a `valid` result describes these programs on four synthetic blocks, one at a time, on one VM with one CPU. It says nothing about real chain traffic, a state of real size, disk, several CPUs, a process that runs for days, or a 99.9th percentile. It is not an adoption, language or gate result.
