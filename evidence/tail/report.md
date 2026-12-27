# Memory use and the slowest blocks (#141)

27 December 2026 · Blood 0.0.24 · Rust 1.97.1

**Questions.** How much memory do BEVM and a program around REVM need at most for a whole block? And how much longer than usual do their slowest blocks take?

**Answer.** Memory has an answer. The slowest blocks don't.

- **Memory:** BEVM's peak for one Amsterdam block that reads 4,000 accounts with 24 KB of code, eight times, is **478 MB. The block itself adds 192 MB of that,** about twice the code that it reads. The rest is there before it: 94 MB of code in the state and 188 MB of JSON. On the three Osaka blocks BEVM needs less memory than the REVM program.
- **Slowest blocks:** both timed runs are [`inconclusive`](#times). There is **no claim about the 95th or 99th percentile or the slowest block of either program,** and none may be quoted from this report. There is no third run.

## Memory

Median of 7 processes, with the smallest and largest, from build `3d895f71` of BEVM's program. "Before" is what the process holds once the state is loaded, and "peak" is the most that it holds from there to the end of the block.

| Block | Program | Before | Peak | The block adds |
|---|---|---:|---:|---:|
| **`reads`, Amsterdam** | **BEVM** | 285.5 MB (285.2–285.7) | **477.9 MB (477.8–478.0)** | **192.4 MB** |
| `reads`, Amsterdam | REVM | | Can't run it | |
| `mixed` | BEVM | 3.8 MB (3.6–3.8) | 5.7 MB (5.6–5.7) | 1.9 MB |
| `mixed` | REVM | 4.3 MB (4.2–4.4) | 7.9 MB (7.7–7.9) | 3.6 MB |
| `spread` | BEVM | 5.8 MB (5.6–5.8) | 8.9 MB (8.8–8.9) | 3.1 MB |
| `spread` | REVM | 6.8 MB (6.6–6.9) | 20.1 MB (20.0–20.2) | 13.3 MB |
| `large` | BEVM | 9.7 MB (9.4–9.7) | 12.9 MB (12.8–13.0) | 3.2 MB |
| `large` | REVM | 16.2 MB (16.0–16.3) | 34.9 MB (34.8–35.1) | 18.7 MB |

- 1 MB is 1,048,576 bytes. Peaks are resident memory, as Linux counts it.
- **REVM's figures include its table of recent hashes,** which can grow to 16 MB for the whole process, once. A long-lived process would not pay for it again with each block.
- **The two programs use different allocators,** glibc's in BEVM and jemalloc in the REVM program. How much of the gap that explains isn't known.
- **REVM's program refuses `reads`** with `INCORRECT_BLOCK_FORMAT`. It was written for Osaka and takes the header fields of Amsterdam for a fault. The library under it, alloy-evm 0.39.0, has Amsterdam's gas rules and requests. So a program for Amsterdam seems possible, but it would need new header rules and a block access list. Nobody has built it here.

**The same again in both timed runs.** They measured memory too, and their inconclusive times don't touch it: [the rule](../../experiments/tail/RULE.md#verdict) lets the memory figures stand. BEVM's program there was `dcaa7d47`, from a newer engine and libsecp256k1. REVM's was `2499ad6e` as above in the first run and `85e1fe15`, built again for [the repaired control](#why-the-control-failed), in the second. Each cell is "before / peak" in MB, the median of 7:

| Block | Program | Memory run, BEVM `3d895f71` | First timed run, BEVM `dcaa7d47` | Second timed run, BEVM `dcaa7d47` |
|---|---|---:|---:|---:|
| **`reads`** | **BEVM** | 285.5 / **477.9** | 285.6 / **478.1** | 285.7 / **478.0** |
| `mixed` | BEVM | 3.8 / 5.7 | 3.9 / 5.7 | 3.9 / 5.7 |
| `mixed` | REVM | 4.3 / 7.9 | 4.3 / 7.8 | 4.2 / 7.8 |
| `spread` | BEVM | 5.8 / 8.9 | 5.8 / 9.0 | 5.9 / 9.0 |
| `spread` | REVM | 6.8 / 20.1 | 6.8 / 20.1 | 6.7 / 20.1 |
| `large` | BEVM | 9.7 / 12.9 | 9.7 / 13.0 | 9.7 / 12.9 |
| `large` | REVM | 16.2 / 34.9 | 16.2 / 34.9 | 16.1 / 35.0 |

## The old figures

The [hashing report](../whole-blocks-hashing/report.md) said that peak memory fell from 1,171 MB to 671 MB. Neither the block nor the script was in the repository. We rebuilt both programs from their commits.

| Block | Runs | `e7f5417`, before | `59df70e`, after |
|---|---:|---:|---:|
| The old report | 1 | 1,171 MB | 671 MB |
| The old block, with the old script | 2 | 1,171 and 1,172 MB | 671 and 671 MB |
| `refused`, made by the committed script | 7 | 1,235.8 MB (1,235.7–1,236.0) | 733.8 MB (643.8–734.1) |
| `reads`, made by the committed script | 7 | 1,299.6 MB (1,299.4–1,299.7) | 733.9 MB (733.7–734.0) |

The run of `7ff54c8` gave the same for the two old programs: 1,235.4 MB (1,235.3–1,235.5) and 733.4 MB (643.3–733.5) for `refused`, 1,299.3 MB (1,299.2–1,299.4) and 733.5 MB (733.4–733.5) for `reads`. The second timed run gave 1,235.5 MB (1,235.3–1,235.6) and 733.5 MB (643.4–733.5) for `refused`, 1,299.2 MB (1,299.2–1,299.4) and 733.5 MB (733.4–733.6) for `reads`.

- **Both old figures were right for their own block.** The old script was still on the machine that made it, and gives them again.
- **The committed block doesn't repeat 1,171 MB.** It takes 1,236 MB, which is 5.5% more. For 671 MB the [rule](../../experiments/tail/RULE.md#memory) says "repeated", because it lies between the smallest and the largest run. But no single run gave it: four gave 734 MB and three, by a longer name, 644 MB.
- **The peaks of these two programs move in steps of up to 90 MB for reasons that have nothing to do with the block.** For the old block `59df70e` takes 671 MB when it is started as `./engine` or by a name of 40, 80, 110 or 150 letters, and 734 MB by one of 55 or 64. So only some lengths do it. With one byte of code in the system contracts, as in the old block, `e7f5417` takes 1,172 MB for `refused` as well. A figure from one run of one block is therefore good to about 90 MB, however often the same run repeats it.
- The saving is as large as reported: 43% in the old report, and 41% and 44% on the two committed blocks.
- The old block was refused. Its header said that no gas was used, so the program stopped before the receipts and the roots. `refused` is `reads` with that header.
- These figures include reading 188 MB of JSON. The table above starts after that, so the two can't be compared.

## Equal work

[Geth v1.17.12](../../experiments/tail/geth/reads.go) builds `reads`, imports its bytes into a new chain and refuses the copy without gas. BEVM gives the same block hash, 97,304,024 gas, eight receipts, roots, and all 4,008 accounts. The old programs accept it with the same hash. For `mixed`, `spread` and `large` both programs equal Geth, and both refuse the 34 [planted faults](../../experiments/blocks/README.md#equal-work). Two runs of the generator gave the same files.

## Every run

The tables come from [memory.json](memory.json). After it, two sizes in the text of the rule were corrected, so the same command ran [once more](memory-again.json). Every median was within 0.1 MB. An earlier run had flaws:

The [first run](memory-first.json) of the memory part followed an earlier version of the rule. Its peaks for a block were the same within 0.5 MB, apart from the old programs, which had no `refused` yet. But it had three flaws, and the rule now says how each was fixed:

- What a process holds before a block included reading the JSON. So `reads` showed 411 MB where it is 286 MB.
- The small Python process that started each program needed 6.2 MB, which hid the memory of `mixed`.
- Every run had the same name, so 7 runs agreed within 0.3 MB and hid the steps above.

**Linux starts a program's peak at that of the process that starts it.** With 300 MB in the driver, `/bin/true` shows a peak of 317 MB. The old script had this fault too: with `/bin/true` in place of BEVM it reports 432 MB. The old figures were above that, so it didn't change them.

## Times

The rule asks for 2,000 single blocks of each program and workload, so that 20 of them are slower than the 99th percentile. **Neither run is valid, so there is no result.** The tables below are here because the rule reports every run. Don't quote their percentiles or slowest blocks.

The medians of the two runs agree: BEVM's time over REVM's was 0.958 and 0.953 on `mixed`, 0.926 and 0.921 on `spread`, and 0.668 and 0.666 on `large`. They still come from inconclusive runs. The valid whole-block figures are in the [signer recovery report](../signer-recovery/report.md).

### The first timed run: inconclusive

**Don't quote these figures.** A control failed, so nobody can say how much of the spread is the machine's.

It ran on 27 December 2026 at `7ff54c8` and took 55 minutes. The other CPUs were 0.3% busy. [times-first.json](times-first.json) has every sample. Times are in milliseconds:

| Inconclusive | Median | 95th | 99th | Slowest | 99th / median | Fixed work, 99th / median, at most 1.05 |
|---|---:|---:|---:|---:|---:|---:|
| `mixed`, BEVM | 10.53 | 10.76 | 10.98 | 17.20 | 1.042 | 1.019 |
| `mixed`, REVM | 10.99 | 11.15 | 11.29 | 20.20 | 1.027 | **1.060, failed** |
| `spread`, BEVM | 13.49 | 13.82 | 14.01 | 14.58 | 1.038 | 1.025 |
| `spread`, REVM | 14.58 | 14.97 | 15.31 | 25.64 | 1.051 | **1.085, failed** |
| `large`, BEVM | 23.61 | 24.32 | 24.66 | 37.67 | 1.045 | 1.028 |
| `large`, REVM | 35.37 | 36.77 | 37.62 | 52.83 | 1.064 | **1.095, failed** |
| `reads`, BEVM | 267.16 | 289.70 | 301.87 | 337.66 | 1.130 | 1.023 |

BEVM's time divided by REVM's, with 95% intervals:

| Inconclusive | Median | 95th | 99th | Slowest |
|---|---:|---:|---:|---:|
| `mixed` | 0.958 (0.953–0.964) | 0.965 (0.957–0.969) | 0.973 (0.961–0.985) | 0.85 (0.63–1.40) |
| `spread` | 0.926 (0.920–0.929) | 0.923 (0.916–0.930) | 0.915 (0.889–0.927) | 0.57 (0.56–0.86) |
| `large` | 0.668 (0.664–0.672) | 0.662 (0.657–0.667) | 0.656 (0.648–0.665) | 0.71 (0.47–0.97) |

- The control of REVM against itself passed: medians within 0.3% and 99th percentiles within 2.2%.
- By the rule's test of position, 4 of the 20 slowest blocks of BEVM on `large` were the program's own. In every other row it was none.

### Why the control failed

The fixed work should take the same time whenever the machine is calm. But the two programs didn't do the same work. BEVM's took 35 ms for each quarter and REVM's 56 ms. REVM's was the emptying of its table of recent hashes, which locks a place in 16 MiB for each hash.

**First experiment: which part of that work varies?** [One changed program](cause.patch) did five kinds of work in turn, a quarter of each in every round. The last row is BEVM's own fixed work from the same sample. The figures are from 4 processes on `mixed`, with other builds on the machine:

| Kind of work | Median | 10th to 90th percentile of all times, from their median | 99th / median | Medians of the processes |
|---|---:|---:|---:|---:|
| REVM's table, as in the timed run | 55.2 ms | −1.4% to +2.3% | 1.054 | 2.1% apart |
| The hash without the table, and plain writes to 16 MiB | 39.4 ms | −0.1% to +0.4% | 1.029 | 0.2% apart |
| **The same, but the first write of each row takes a lock** | **53.2 ms** | **−3.5% to +4.1%** | **1.077** | **6.1% apart** |
| The hash alone | 38.9 ms | −0.1% to +0.4% | 1.029 | 0.1% apart |
| Arithmetic, and plain writes to 16 MiB | 36.2 ms | −0.2% to +0.2% | 1.033 | 0.1% apart |
| BEVM's program, as in the timed run: plain writes, no lock | 35.2 ms | −0.4% to +4.4% | 1.047 | 4.6% apart |

One locked write in place of a plain one brought back the extra 14 ms, and the largest 99th percentile. The processor can put a plain write aside and go on, but a locked one has to wait until the memory answers. The medians of the processes are less clear: BEVM's program, with no lock, had one process 4.6% slower than the others, against 6.1% for the locked row. That one process widens the spread of BEVM's times too, to 4.8 points between the 10th and 90th percentile, against 3.7 for REVM's table and 7.6 for the locked row. So a lock isn't the only thing that sets times apart, and 4 processes can't say how much it adds. The locked row and the 99th percentiles still point to a control that measured the speed of the memory. What made the memory's speed change isn't known. Other machines on the same host could, and so could the builds beside this experiment.

Two more samples ran beside heavier builds. Every kind of work was interrupted there, so their 99th percentiles are useless. In the busiest one, the two kinds with a lock took 10% and 14% longer than above, and the others at most 2%. [cause.json](cause.json) has all three.

**Second experiment: does the repair work?** The program of the timed run and the repaired one took turns, 4 processes of 40 blocks for each workload, again beside other builds:

| Workload | REVM's fixed work before, 99th / median | Repaired | REVM's median block after the repair |
|---|---:|---:|---:|
| `mixed` | 1.069 | 1.027 | 0.6% slower |
| `spread` | 1.084 | 1.011 | 0.8% faster |
| `large` | 1.124 | 1.009 | 1.9% faster |

The old fixed work spreads here about as much as in the timed run, and the repaired one doesn't. BEVM's went to 1.056 once, on `spread`, because of the other builds. The last column is noise, or a small effect of compiling the program again. 160 blocks can't tell which.

**The repair:** REVM's program now times the same hashes and writes as BEVM's, and then empties its table without a timer. The limit is still 1.05. BEVM's program is the same file as in the timed run. The two still use their own code for the hash, so a quarter takes about 35 ms in one and 45 ms in the other. [The rule](../../experiments/tail/RULE.md#times) says what changed after the ratios had been seen, and why that can't favour either engine.

### The second timed run

**Inconclusive. Don't quote these figures.** It ran on 27 December 2026 at `6873548`, with the repaired control, and took 73 minutes. The other CPUs were 0.3% busy and stolen time was 68 ticks (19 in the first run). [times-second.json](times-second.json) has every sample. Times are in milliseconds:

| Inconclusive | Median | 95th | 99th | Slowest | 99th / median | Fixed work, 99th / median, at most 1.05 |
|---|---:|---:|---:|---:|---:|---:|
| `mixed`, BEVM | 10.50 | 10.73 | 11.63 | 17.35 | 1.108 | **1.076, failed** |
| `mixed`, REVM | 11.02 | 11.32 | 16.96 | 18.27 | 1.539 | **1.125, failed** |
| `spread`, BEVM | 13.46 | 14.02 | 21.00 | 28.35 | 1.560 | **1.633, failed** |
| `spread`, REVM | 14.61 | 15.15 | 22.28 | 24.64 | 1.525 | **1.242, failed** |
| `large`, BEVM | 23.52 | 24.43 | 34.72 | 39.65 | 1.476 | **1.530, failed** |
| `large`, REVM | 35.34 | 37.10 | 41.05 | 52.23 | 1.162 | **1.069, failed** |
| `reads`, BEVM | 267.81 | 308.16 | 330.09 | 354.74 | 1.233 | **1.692, failed** |

BEVM's time divided by REVM's, with 95% intervals:

| Inconclusive | Median | 95th | 99th | Slowest |
|---|---:|---:|---:|---:|
| `mixed` | 0.953 (0.948–0.958) | 0.948 (0.912–0.960) | 0.686 (0.644–0.973) | 0.95 (0.62–0.97) |
| `spread` | 0.921 (0.914–0.928) | 0.926 (0.918–1.257) | 0.942 (0.885–0.947) | 1.15 (0.72–1.15) |
| `large` | 0.666 (0.660–0.673) | 0.658 (0.645–0.677) | 0.846 (0.496–0.955) | 0.76 (0.66–0.83) |

- **The intervals of the ratios on `mixed` and `spread` are narrower here than independent ones.** The driver resamples both programs with the same rounds, because both use the same seed. The rule didn't say so; this was found in review after both runs. With each program's rounds drawn on its own (5,000 resamples, seed 20261223), the second run's 99th percentile ratio would be 0.62–1.41 on `mixed`, 0.62–1.39 on `spread` and 0.51–0.95 on `large`, about the same as above.
- The control of REVM against itself failed on the 99th percentile: 35% apart on `mixed`, 48% on `spread` and 21% on `large`, where 10% is allowed. The medians were within 0.5%.
- By the rule's test of position, 1 of the 20 slowest blocks of BEVM on `large` was the program's own. In every other row it was none.

### What the control shows

The 99th percentile of the fixed work in each round, over the median of all rounds of that row. As in the rule, each process's first four quarters are left out. A round is one process of 200 blocks:

| Fixed work, second run | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mixed`, BEVM | **1.70** | 1.02 | 1.03 | 1.01 | 1.01 | 1.01 | 1.01 | 1.01 | 1.01 | 1.08 |
| `mixed`, REVM | **1.29** | 1.01 | **1.16** | **1.21** | 1.04 | 1.02 | 1.01 | 1.01 | 1.00 | 1.09 |
| `spread`, BEVM | **1.72** | 1.02 | 1.05 | 1.01 | 1.03 | 1.00 | 1.01 | 1.01 | 1.02 | 1.05 |
| `spread`, REVM | **1.33** | 1.02 | 1.03 | 1.01 | **1.12** | 1.01 | 1.01 | 1.03 | 1.01 | 1.06 |
| `large`, BEVM | **1.70** | **1.46** | 1.08 | 1.02 | 1.01 | 1.01 | 1.04 | 1.01 | 1.00 | 1.03 |
| `large`, REVM | 1.02 | 1.02 | **1.26** | 1.01 | 1.04 | 1.00 | 1.01 | 1.00 | 1.03 | 1.03 |
| `reads`, BEVM | 1.04 | **1.63** | **1.74** | 1.09 | 1.06 | 1.02 | 1.01 | 1.01 | 1.06 | 1.01 |

Values from 1.10 are bold. They are all in rounds 1 to 5. Most later ones are near 1.01.

- Work that is always the same took up to 1.7 times its usual time, in both programs.
- The other CPUs were idle, at 0.3%, and stolen time was 68 ticks.
- So the repaired control works: it caught a machine that wasn't steady. This shared cloud VM isn't steady enough for a 99th percentile.
- The cause outside the VM isn't known.

## Inputs

- Memory, first: engine `core/` of `df203df`, measured at `7adfdae`. [Rule](../../experiments/tail/RULE.md), [programs and steps](../../experiments/tail/README.md). [memory.json](memory.json) has every peak and the hashes of all inputs.
- `bevm-blocks` `3d895f71d4ec49bb0a4e7ad036d19a08c135ed9e5986bf5552fabfc95f13c81c`
- The first timed run, with memory again: `7ff54c8`, `bevm-blocks` `dcaa7d47a31c545a763fdd48ccb625308d0921a6d26823a92b329ab29fd727e6`. The second timed run, at `6873548`, used the same file.
- `revm-blocks` `2499ad6e13f0df28890a6e362c267632fd6c17b183025fdbab48238f20bc5e56` for all of these, and `85e1fe151f3190f45a3fd5ec9dbb92b202fd149b2640d79cf70c4ed6b3b0c95f` for the second timed run
- `e7f5417` `5dccece5bcb17c8be21985c02e913ac322b19cd9385c75e1b7cd4fdc74bf9c0b` and `59df70e` `fb2ac3fb9ae20adb2aca320915b04cccc8c5eab2173b453972e50e9100a5ffb6`, both with Blood 0.0.22
- `reads.json` `773a1f16bd6491eb671fcf554cf216bb72c4e2c5d334d1b6acf86e675144b2ac`
- The old block, which isn't in the repository: `ba0cbb6a8b1a1751159cea5f5ad6d43a40e25cb04f288f847929feb2e785c25f`
- [times-second.json](times-second.json) has the hashes of all inputs of the second timed run.
- One Linux x86-64 cloud VM with 4 Intel Xeon vCPUs and 16 GB, kernel 6.18.44, huge pages on request only. Other builds ran beside the memory run, which doesn't change a peak.

## Limits

- Four synthetic blocks on one VM, each run once in a new process. A process that runs for days can hold more.
- `reads` is built to be hard on memory. It says nothing about real traffic.
- There is no figure for the slowest blocks. The two inconclusive runs say nothing about either program's tail.
- BEVM's peak for `reads` didn't move between runs or with the name of the program. Another state or allocator could still move it, as it moved the old programs.

**Next decision,** for the owner: whether a dedicated machine is worth it for the slowest-block figures.
