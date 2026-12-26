# Whole blocks: do both programs do the same work? (#125)

26 December 2026 · Blood 0.0.22 · Rust 1.97.1 · **nothing has been timed**

**Question.** Before BEVM and REVM are timed on whole blocks, do both programs get the same results as Geth, and refuse the same faulty blocks?

**Answer.** Yes, for all three workloads and all 34 planted faults.

## Result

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

- Engine: `3825bf4`, with the committed native library.
- Programs, workloads and their limits: [experiments/blocks](../../experiments/blocks/README.md). The hashes of the inputs are in [SHA256SUMS](../../experiments/blocks/geth/SHA256SUMS). Two runs of the generator gave the same files.
- `bevm-blocks` `7833d446afc5c9459687693f68eec642b73b96bcedc85da77045890ae1bdac13`
- `revm-blocks` `43b9398c975c787d77c049672dab3c1c2f1a5f0bd6d9af4d9118556a7e21302e`
- One Linux x86-64 cloud VM. Rust binaries embed build paths, so the second hash can differ elsewhere.

## Replay

Follow [the steps](../../experiments/blocks/README.md#run) up to `--check-only`, which shows no time.

## What we found on the way

- alloy keeps recent hashes for the whole process. A block that runs twice finds nearly all of them there, which no real block does. The REVM program now replaces them between two timed blocks, outside the timer, and a test counts that under 4% survive.
- A first version of that used a table of 8,192 entries. On `large` it found 3,201 hashes where the default of 131,072 finds 20,560, so it would have slowed REVM. The program keeps the default.

## Limits

- Only a withdrawal request has data. There is no deposit, consolidation, type 1 or type 4 transaction, and no precompile beyond what these contracts use. The [corpus of block tests](../block-corpus/report.md) covers those for BEVM.
- Geth built the blocks and also checked them. Its generator and its import share the engine, but both programs here agree with it independently.
- The faults are planted in `mixed` only.

**Next.** Time both by [the rule](../../experiments/blocks/RULE.md) on a quiet machine, and publish what it shows.
