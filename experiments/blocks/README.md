# Whole blocks, BEVM against REVM

How long do BEVM and REVM take for the same whole block? The [earlier timings](../workloads/RULE.md) cover only the transactions of a block. Here each program gets the bytes of a block, the header of its parent and the state before it, and has to say whether the block is valid. [RULE.md](RULE.md) says how it is timed. The [newest report](../../evidence/signer-recovery/report.md) has the result. There are two earlier ones, [after](../../evidence/whole-blocks-hashing/report.md) and [before](../../evidence/whole-blocks/report.md) BEVM was changed to hash less.

## The two programs

**BEVM** is [`bevm_block.run_block`](../../core/bevm_block/run.blood) with the native library that users install.

**REVM** is a library for transactions, so the rest of the block needs a program around it. Its own `revme btest` takes the header as given and computes no state root. We use what a careful REVM user would:

- [alloy-evm](https://github.com/alloy-rs/evm) 0.39.0 runs the block. Its `EthBlockExecutor` is maintained next to REVM, and Reth uses it.
- alloy-consensus and alloy-trie read the block, recover the signers and compute the roots.
- REVM is 43.0.3, which is tag v120 at the commit that the [parity kit](../../parity/README.md) pins.
- It is built with the settings of [a Reth release](../../evidence/benchmarks-fast-revm/report.md#how-reth-builds-its-releases): full LTO, one codegen unit, x86-64-v3, jemalloc, assembly Keccak and a process-wide table of recent hashes.
- [About 15 lines](revm/src/main.rs) of ours check the header against its parent. Reth has them in a crate that it does not publish.

The state root is part of the comparison, because both sides can compute it in the same way: from every account and slot, with nothing kept from before. Ethereum clients update a stored tree instead, which neither program does. `rootless` therefore times the same block without it.

## Where they differ

| Difference | Favours |
|---|---|
| BEVM can take a refused block back and keeps what that needs. After an error the REVM program's state is lost | REVM |
| REVM analyses bytecode when the state is loaded, outside the timer. BEVM looks for jump destinations while it runs | REVM |
| REVM keeps the hash of each account's code. BEVM hashes the code again for a state root, but only once for up to eight different ones | REVM |
| BEVM hashes eight keys or leaves of a trie at a time, in the vector registers of one CPU. alloy hashes them one by one | BEVM |
| REVM's table of recent hashes has 131,072 entries and serves every input up to 87 bytes. BEVM's has up to 1,024 and serves only 64-byte inputs of the KECCAK256 instruction. For the logs bloom it remembers 256 addresses and topics of the block. About 1 in 50 of REVM's entries survives from one block to the next | REVM |
| REVM recovers the signers of a block with libsecp256k1 0.4.1, and uses 0.6.0 for ECRECOVER and type 4 authorities. BEVM uses 0.4.1 for all three | Not known |
| BEVM's libsecp256k1 is built by Clang for x86-64-v3. The Rust crate builds REVM's with the C compiler of the machine for any x86-64 processor | BEVM |
| BEVM hashes the transactions as they came. alloy encodes them again | BEVM |
| Without the root, BEVM asks a source for each account and slot that its state doesn't list | REVM |
| Reth can also compile hot contracts, recover signers on several CPUs and update its state root in parallel. Those are not in REVM's library, and everything here runs on one CPU | BEVM |

## Workloads

[geth/main.go](geth/main.go) writes them with Geth v1.17.12. They are synthetic, deterministic and valid Osaka blocks of 258 transactions and about 10.9 million gas:

| Workload | What it has | Why |
|---|---|---|
| `mixed` | The 256 transactions of the [published mixed block](../workloads/fixtures/README.md), now signed: 64 ether transfers, 128 token transfers and 64 swaps by 32 users on one pool. 41 accounts | It continues the published figure |
| `spread` | The same kinds of transactions, each with a sender and a receiver of its own, and each four with a pool and two tokens of their own. 710 accounts | It rarely returns to an account or slot, so a table of recent hashes helps less |
| `large` | The block of `mixed` with 10,000 more accounts and 10,000 more slots, which it never touches | It shows what a root of the whole state costs. A real state is far larger |

Each block also has 16 withdrawals, the two system calls at its start, one blob transaction and one withdrawal request, so that every comparison with the header has something to compare. A quarter of the transactions are legacy and most of the others type 2.

## Equal work

Geth builds each block and then imports its bytes into a new chain. `NAME.geth.json` holds what it found. The runner compares both programs with it before any timing: block hash, gas, every receipt, the requests, the roots, and every account and slot.

`faults.json` holds the block of `mixed` and 34 copies with [one fault each](geth/faults.go): eight wrong results in the header, 13 broken header rules, 11 wrong transactions or withdrawals and two byte strings that are no block. Geth, BEVM and the REVM program refuse all of them, and the runner checks that each program gives the right reason.

## Run

You need the [native prerequisites](../../docs/evm-replay.md#prerequisites), Rust 1.97.1, Go and about 3 GB of disk.

```bash
W=$(mktemp -d) d=experiments/blocks
bash $d/geth/run.sh "$W/geth"
bash $d/blood/build.sh "$W/bevm" && bash $d/revm/build.sh "$W/revm"
python3 -B $d/test_run.py
python3 -B $d/run.py --check-only "$W/bevm/bevm-blocks" "$W/revm/revm-blocks" "$W/geth/cases"
taskset -c 3 python3 -B $d/run.py "$W/bevm/bevm-blocks" "$W/revm/revm-blocks" "$W/geth/cases" "$W/results"
```

`--check-only` compares the work and shows no time. In `revm/`, `cargo test --features stats` proves that the REVM program forgets its hashes between two blocks.
