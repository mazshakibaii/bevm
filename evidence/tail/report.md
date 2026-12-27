# Memory use and the slowest blocks (#141)

27 December 2026 · Blood 0.0.24 · Rust 1.97.1

> **Unfinished.** The memory figures are here. The spread of block times is not measured yet, because it needs a machine with nothing else running.

**Questions.** How much memory do BEVM and a program around REVM need at most for a whole block? And how much longer than usual do their slowest blocks take?

**Answer so far.** BEVM's peak for one Amsterdam block that reads 4,000 accounts with 24 KB of code, eight times, is **478 MB. The block itself adds 192 MB of that,** about twice the code that it reads. The rest is there before it: 94 MB of code in the state and 188 MB of JSON. On the three Osaka blocks BEVM needs less memory than the REVM program.

## Memory

Median of 7 processes, with the smallest and largest. "Before" is what the process holds once the state is loaded, and "peak" is the most that it holds from there to the end of the block.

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

## The old figures

The [hashing report](../whole-blocks-hashing/report.md) said that peak memory fell from 1,171 MB to 671 MB. Neither the block nor the script was in the repository. We rebuilt both programs from their commits.

| Block | Runs | `e7f5417`, before | `59df70e`, after |
|---|---:|---:|---:|
| The old report | 1 | 1,171 MB | 671 MB |
| The old block, with the old script | 2 | 1,171 and 1,172 MB | 671 and 671 MB |
| `refused`, made by the committed script | 7 | 1,235.8 MB (1,235.7–1,236.0) | 733.8 MB (643.8–734.1) |
| `reads`, made by the committed script | 7 | 1,299.6 MB (1,299.4–1,299.7) | 733.9 MB (733.7–734.0) |

- **Both old figures were right for their own block.** The old script was still on the machine that made it, and gives them again.
- **The committed block doesn't repeat 1,171 MB.** It takes 1,236 MB, which is 5.5% more. For 671 MB the [rule](../../experiments/tail/RULE.md#memory) says "repeated", because it lies between the smallest and the largest run. But no single run gave it: four gave 734 MB and three, by a longer name, 644 MB.
- **The peaks of these two programs move in steps of up to 90 MB for reasons that have nothing to do with the block.** `59df70e` takes 671 MB for the old block when it is started as `./engine`, and 734 MB when its name is longer. With one byte of code in the system contracts, as in the old block, `e7f5417` takes 1,172 MB for `refused` as well. A figure from one run of one block is therefore good to about 90 MB, however often the same run repeats it.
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

Not measured yet. The rule asks for 2,000 single blocks of each program and workload, so that 20 of them are slower than the 99th percentile.

## Inputs

- Engine: `core/` of `df203df`, measured at `7adfdae`. [Rule](../../experiments/tail/RULE.md), [programs and steps](../../experiments/tail/README.md). [memory.json](memory.json) has every peak and the hashes of all inputs.
- `bevm-blocks` `3d895f71d4ec49bb0a4e7ad036d19a08c135ed9e5986bf5552fabfc95f13c81c`
- `revm-blocks` `2499ad6e13f0df28890a6e362c267632fd6c17b183025fdbab48238f20bc5e56`
- `e7f5417` `5dccece5bcb17c8be21985c02e913ac322b19cd9385c75e1b7cd4fdc74bf9c0b` and `59df70e` `fb2ac3fb9ae20adb2aca320915b04cccc8c5eab2173b453972e50e9100a5ffb6`, both with Blood 0.0.22
- `reads.json` `773a1f16bd6491eb671fcf554cf216bb72c4e2c5d334d1b6acf86e675144b2ac`
- The old block, which isn't in the repository: `ba0cbb6a8b1a1751159cea5f5ad6d43a40e25cb04f288f847929feb2e785c25f`
- One Linux x86-64 cloud VM with 4 Intel Xeon vCPUs and 16 GB, kernel 6.18.44, huge pages on request only. Other builds ran beside it, which doesn't change a peak.

## Limits

- Four synthetic blocks on one VM, each run once in a new process. A process that runs for days can hold more.
- `reads` is built to be hard on memory. It says nothing about real traffic.
- BEVM's peak for `reads` didn't move between runs or with the name of the program. Another state or allocator could still move it, as it moved the old programs.

**Next decision.** None until the times are there.
