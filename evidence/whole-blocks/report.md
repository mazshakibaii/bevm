# Whole blocks, BEVM against REVM (#125)

26 December 2026 · Blood 0.0.22 · Rust 1.97.1

**There are newer runs:** [after BEVM was changed to hash less](../whole-blocks-hashing/report.md) and [with a newer signature library](../signer-recovery/report.md). This one stays as it was measured.

**Question.** How long do BEVM and a program around REVM take for the same whole Osaka block, from its bytes to a checked result?

**Answer.** BEVM is slower. **It took 1.18 times as long as REVM on the primary block, with a 95% interval of 1.178 to 1.181,** and between 1.16 and 1.23 times as long on all six results. The run was valid on the first attempt. Both programs first gave the same results as Geth and refused the same 34 faulty blocks.

This is not at odds with the [transaction benchmarks](../benchmarks-v0.2.0/report.md), where BEVM is faster. They leave out signatures, hashing for the header and roots, which are most of a whole block.

## Times

| Block | What is timed | REVM (Rust) | BEVM (Blood) | BEVM / REVM | 95% interval |
|---|---|---:|---:|---:|---:|
| **`mixed`** | **Whole block** | **10.93 ms** | **12.88 ms** | **1.179** | **1.178–1.181** |
| `spread` | Whole block | 14.39 ms | 17.60 ms | 1.226 | 1.223–1.231 |
| `large` | Whole block | 34.96 ms | 40.45 ms | 1.164 | 1.157–1.166 |
| `mixed` | Without the state root | 10.72 ms | 12.65 ms | 1.180 | 1.179–1.181 |
| `spread` | Without the state root | 11.47 ms | 13.58 ms | 1.185 | 1.182–1.186 |
| `large` | Without the state root | 10.81 ms | 13.21 ms | 1.222 | 1.220–1.223 |

Over 1 means that BEVM took longer. Times are medians for one block. Each ratio is the median of 36 paired ratios, so it can differ from the ratio of the two times. All raw batches are in [revm.json](revm.json).

`mixed` is the block of the transaction benchmarks with signatures. `spread` rarely returns to an account. `large` is `mixed` with 10,000 more accounts. The [workloads](../../experiments/blocks/README.md#workloads) and [the differences between the programs](../../experiments/blocks/README.md#where-they-differ) are described with the scripts.

## Controls

REVM against itself, which must stay within 0.95 to 1.05:

| | `mixed` | `spread` | `large` |
|---|---:|---:|---:|
| Whole block | 0.998–1.005 | 0.999–1.005 | 0.998–1.004 |
| Without the state root | 0.997–1.005 | 0.998–1.003 | 0.999–1.004 |

- The shortest batch was 96.3 ms, over the 50 ms floor.
- The first and last 18 pairs differ most on `large`, from 1.157 to 1.166.
- The other CPUs were 0.1% busy on average. Steal time rose by 20 ticks in 27 minutes.

## Where the work goes

A separate count of instructions with Valgrind 3 on `mixed`, for one whole block. **These are not times,** and they come from builds of the same sources with function names kept.

| Work | REVM, million | BEVM, million |
|---|---:|---:|
| Signatures, in libsecp256k1 | 125.8 | 117.6 |
| Keccak | 8.1 | 27.2 |
| Transactions and EVM | 8.2 | 11.2 |
| Memory | 1.0 | 6.2 |
| Tries, RLP and the rest | 1.5 | 5.2 |
| **All** | **144.6** | **167.5** |

- **Signatures are about 70% of BEVM's instructions,** and both programs use the C library for them.
- **Hashing is most of the gap.** BEVM computes 4,619 hashes for this block, and REVM 1,377. REVM keeps recent hashes for the whole process.
- **2,818 of BEVM's hashes are for the logs bloom.** It hashes the address and topics of every log, twice: once for the receipt and once for the header. Computing each receipt's bloom once would save 1,409 of them. Remembering repeated addresses and topics would save most of the rest.

What a change there would save in time has not been measured.

## Equal work

[Geth v1.17.12](../../experiments/blocks/geth/main.go) built each block, imported its bytes into a new chain and wrote down what it found. Both programs then ran the same bytes.

| Block | Transactions | Gas | Accounts before | Accounts after | BEVM and REVM equal Geth |
|---|---:|---:|---:|---:|---|
| `mixed` | 258 | 10,921,445 | 41 | 42 | Yes |
| `spread` | 258 | 10,921,409 | 710 | 727 | Yes |
| `large` | 258 | 10,921,445 | 10,041 | 10,042 | Yes |

"Equal" covers the block hash, the gas, the bytes of all 258 receipts, the withdrawal request, the state and receipts roots, and every nonce, balance, code and slot after the block. Each program also compares the other header fields itself.

| Faults | Planted | Refused by Geth | By BEVM | By the REVM program |
|---|---:|---:|---:|---:|
| Wrong result in the header | 8 | 8 | 8 | 8 |
| Broken header rule | 13 | 13 | 13 | 13 |
| Wrong transaction or withdrawal | 11 | 11 | 11 | 11 |
| Not a block | 2 | 2 | 2 | 2 |

The runner checks that BEVM and the REVM program each give the expected reason. The expected names come from the fault that was planted, and we read Geth's reasons by hand.

## Inputs

- Engine: `eb367a6`, with the committed native library.
- Programs, workloads and their limits: [experiments/blocks](../../experiments/blocks/README.md). The hashes of the inputs are in [SHA256SUMS](../../experiments/blocks/geth/SHA256SUMS). Two runs of the generator gave the same files.
- `bevm-blocks` `ce3b373912eceb1cea1f4ef56b9c19b1b0942aae548fe7af3d51a3e378be5286`
- `revm-blocks` `43b9398c975c787d77c049672dab3c1c2f1a5f0bd6d9af4d9118556a7e21302e`
- One Linux x86-64 cloud VM with 4 Intel Xeon vCPUs, kernel 6.18.44, everything pinned to CPU 3. Rust binaries embed build paths, so the second hash can differ elsewhere.

## Replay

Follow [the steps](../../experiments/blocks/README.md#run). `--check-only` compares the work and shows no time.

## What we found on the way

- alloy keeps recent hashes for the whole process. A block that runs twice finds nearly all of them there, which no real block does. The REVM program now replaces them between two timed blocks, outside the timer, and a test counts that under 4% survive.
- A first version of that used a table of 8,192 entries. On `large` it found 3,201 hashes where the default of 131,072 finds 20,560, so it would have slowed REVM. The program keeps the default.

## Limits

- Three synthetic blocks on one shared VM. Another machine or build can give a ratio outside the intervals.
- Nothing is said about real chain traffic, a state of real size, disk, several CPUs, memory use or arm64. Clients update a stored tree and don't compute the root from every account.
- alloy-evm runs the block on the REVM side, so this is not a time for REVM alone.
- Only a withdrawal request has data. There is no deposit, consolidation, type 1 or type 4 transaction, and no precompile beyond what these contracts use. The [corpus of block tests](../block-corpus/report.md) covers those for BEVM.
- Geth built the blocks and also checked them. Its generator and its import share the engine, but both programs here agree with it independently.
- The faults are planted in `mixed` only.

**Next decision.** Whether to make the logs bloom cheaper before the next comparison. The owner chose to, and the newer run has the result.
