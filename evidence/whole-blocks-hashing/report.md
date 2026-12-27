# Whole blocks after the hashing work (#125, #128)

27 December 2026 · Blood 0.0.22 · Rust 1.97.1

**There is a [newer run](../signer-recovery/report.md),** with a newer signature library. This one stays as it was measured.

**Question.** How long do BEVM and a program around REVM take for the same whole Osaka block, now that BEVM hashes less?

**Answer.** BEVM is still slower on the primary block. **It took 1.089 times as long as REVM, with a 95% interval of 1.088 to 1.090.** The [first run](../whole-blocks/report.md) had 1.179. On the block with 10,000 more accounts BEVM is now faster, at 0.721. The run was valid on the first attempt, and both programs first gave the same results as Geth.

## Times

| Block | What is timed | REVM (Rust) | BEVM (Blood) | BEVM / REVM | 95% interval | First run |
|---|---|---:|---:|---:|---:|---:|
| **`mixed`** | **Whole block** | **10.91 ms** | **11.87 ms** | **1.089** | **1.088–1.090** | 1.179 |
| `spread` | Whole block | 14.26 ms | 14.58 ms | 1.022 | 1.020–1.024 | 1.226 |
| `large` | Whole block | 34.65 ms | 24.92 ms | 0.721 | 0.719–0.726 | 1.164 |
| `mixed` | Without the state root | 10.70 ms | 11.73 ms | 1.096 | 1.095–1.098 | 1.180 |
| `spread` | Without the state root | 11.40 ms | 12.72 ms | 1.116 | 1.115–1.117 | 1.185 |
| `large` | Without the state root | 10.77 ms | 12.17 ms | 1.130 | 1.128–1.132 | 1.222 |

Over 1 means that BEVM took longer. Times are medians for one block. Each ratio is the median of 36 paired ratios, so it can differ from the ratio of the two times. All raw batches are in [revm.json](revm.json).

- **The gain on `large` comes from the state root,** which here covers every account. Ethereum clients update a stored tree instead, so they would not see it. Without the root, BEVM is slower on all three blocks.
- The REVM program, the workloads and the rule are those of the first run. The VM is of the same kind, with a newer build of the same kernel (`fc-v5796` instead of `fc-v5705`). REVM's times moved by less than 1%. Each ratio compares two programs in one run, so only the last column spans both VMs.

## What changed in BEVM

| Change | Where |
|---|---|
| The bloom of each receipt is computed once, not again for the header, and recent addresses and topics are remembered | [roots.blood](../../core/bevm_block/roots.blood) |
| All storage tries are built in one pass, and keys and leaves are hashed eight at a time in vector registers | [tries.blood](../../core/eth_trie/tries.blood), [hashes.blood](../../core/eth_trie/hashes.blood) |
| A state root hashes the same code once, for up to eight different ones | [roots.blood](../../core/bevm_block/roots.blood) |
| The signer code allocates less | [crypto.blood](../../standalone/bevm_native/crypto.blood) |

What a block can be taken back to is also kept once for each account and slot, no longer once for each transaction. On an Amsterdam block of eight transactions that each read 4,000 accounts with 24 KB of code, peak memory fell from 1,171 MB to 671 MB. That is one run of each program, and Osaka stayed at 639 MB. The block and the script aren't in this repository, so take these three figures as a rough guide.

## Where the work goes

A separate count of instructions with Valgrind 3 on `mixed`, for one whole block. **These are not times,** and they come from builds of the same sources with function names kept.

| Work | REVM, million | BEVM before, million | BEVM now, million |
|---|---:|---:|---:|
| Signatures, in libsecp256k1 | 125.8 | 117.6 | 117.0 |
| Keccak | 8.1 | 27.2 | 9.4 |
| Transactions and EVM | 8.2 | 11.2 | 11.4 |
| Memory | 1.0 | 6.2 | 4.1 |
| Tries, RLP and the rest | 1.5 | 5.2 | 3.7 |
| **All** | **144.6** | **167.5** | **145.6** |

- **BEVM computes 1,779 hashes for this block,** 880 of them eight at a time. It was 4,619. REVM computes 1,377.
- **The instructions are now within 1%, but the time is not.** So most of what is left is not extra work of BEVM's own code. The count doesn't say what it is. The two programs link different releases of libsecp256k1, 0.2.0 in BEVM and 0.4.1 in REVM, and signatures are 80% of the instructions, so that is the first thing to test.

## Controls

REVM against itself, which must stay within 0.95 to 1.05:

| | `mixed` | `spread` | `large` |
|---|---:|---:|---:|
| Whole block | 1.000–1.002 | 1.000–1.002 | 0.999–1.006 |
| Without the state root | 0.999–1.001 | 0.999–1.002 | 0.999–1.001 |

- The shortest batch was 106.0 ms, over the 50 ms floor.
- The first and last 18 pairs differ most on whole `spread`, from 1.023 to 1.019.
- The other CPUs were 0.2% busy on average. Steal time rose by 12 ticks in 27 minutes.

## Equal results

Both programs matched [Geth v1.17.12](../../experiments/blocks/geth/main.go) on all three blocks before the timing: the block hash, the gas, all 258 receipts, the withdrawal request, the state and receipts roots, and every account and slot. Both refused the same 34 planted faults for the expected reasons.

BEVM also gave the same answer as before to all 83,611 [official block tests](../block-parity/report.md). The four [transaction workloads](../benchmarks-v0.2.0/report.md) need exactly as many instructions as before.

## Inputs

- Engine: `741e567`, with the committed native library.
- `bevm-blocks` `1c994ebc04e9859b339564102aba3d17a4ff7a1de4942146e75d6ffb6d9182b8`
- `revm-blocks` `43b9398c975c787d77c049672dab3c1c2f1a5f0bd6d9af4d9118556a7e21302e`, the binary of the first run
- [Rule](../../experiments/blocks/RULE.md), [programs and workloads](../../experiments/blocks/README.md), and [the differences between the programs](../../experiments/blocks/README.md#where-they-differ).
- One Linux x86-64 cloud VM with 4 Intel Xeon vCPUs, kernel 6.18.44, everything pinned to CPU 3.

## Replay

Follow [the steps](../../experiments/blocks/README.md#run).

## Limits

- Three synthetic blocks on one shared VM. The changes were made with these blocks in view, so other blocks can gain less.
- BEVM's vector code uses AVX2. Other processors were not timed.
- The [limits of the first run](../whole-blocks/report.md#limits) hold here too.

**Next decision.** Whether to try a newer libsecp256k1 in BEVM's native library.
