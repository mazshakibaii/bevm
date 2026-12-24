# REVM side of the workload benchmark

`revm-bench ITERATIONS < CASE.jsonl` runs one ordered synthetic Osaka sequence on pinned REVM v120 (`6b2e655b`, crate 43.0.3). It makes one untimed reference pass, then ITERATIONS timed passes.

```sh
bash experiments/workloads/revm/build.sh /absolute/new/dir   # writes /absolute/new/dir/revm-bench
CARGO_TARGET_DIR=/absolute/new/dir/target cargo test --release --locked --manifest-path /absolute/new/dir/crate/Cargo.toml
```

The build copies `Cargo.toml` and `Cargo.lock` from [the state reference](../../../adapters/state/revm/), so this directory holds no second pin. Cargo therefore calls the binary `state-reference` until the script copies it. The first build downloads the locked public crates into `CARGO_HOME`.

## Input and output

Each line has the exact fields of `bevm.tx_parse`. The first line has the full `pre`, later lines have `{}`. All lines share one `env`, ids are unique, and transactions are type 0 calls with equal fees and an empty `accessList`. Each gas limit must fit in the block gas that earlier transactions left. Every transaction must succeed.

Standard output is one `bevm.tx_accepted` object per transaction from the reference pass, then `{"elapsedNs":…,"iterations":…,"gasUsed":…}`. `gasUsed` is the sum of one sequence. `elapsedNs` is the sum of all timed passes. Accounts and slots are sorted, while Blood keeps first-seen order, so compare parsed objects. Any fault, including `BLOCKHASH`, exits nonzero with a reason on stderr and nothing on stdout.

## What the timer covers

| Inside | Outside |
|---|---|
| For each transaction in order: `transact_commit` (validation, fees, execution, logs, journal finalisation, commit to `CacheDB`) and storing its result | JSON parsing, code hashing and bytecode analysis, once per process |
| Two monotonic clock reads per pass | Per pass: cloning the prestate and transactions, building the EVM, allocating the result list, comparing results, dropping the pass |

Each pass has a fresh EVM and a pristine `CacheDB`. The EVM, its context and its state are reused within the pass. Clones share the analysed bytecode by reference count. After each pass every full `ExecutionResult` (success, output, gas including refunds, logs) must equal the reference. After the last pass the whole resulting state must too.

## Configuration

- Ordinary mainnet handler, instruction table and precompiles, `SpecId::OSAKA`, chain ID 1. No check is disabled and no inspector runs.
- `CacheDB` is REVM's standard in-memory database, over an empty one. Every transaction is finalised and committed on its own, as a client needs for per-transaction receipts. `transact_many_commit` would commit once per block. It is not used.
- Default features plus `serde`. Release profile: `opt-level = 3`, thin LTO, 16 codegen units, unwinding kept. No `RUSTFLAGS`, so generic x86-64 rather than `target-cpu=native`. The system allocator, no PGO.

## Limits

No signatures, system calls, withdrawals, requests, trie roots, receipt encoding or disk. It is execution of a block's transactions, not block processing.
