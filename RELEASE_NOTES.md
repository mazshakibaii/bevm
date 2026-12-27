# BEVM

**We recommend BEVM for simulating transactions, tracing bytecode and testing EVM behaviour in Blood.** Choose a mainnet fork from Frontier to Osaka, or the coming Amsterdam. Supply the starting state, run a transaction and inspect the gas, logs and state changes. You can also step through execution one instruction at a time.

The [MIT-licensed source](LICENSE) is available on [GitHub](https://github.com/mazshakibaii/bevm). With Blood 0.0.24 installed, run the [transfer example](core/transfer/transfer.blood) from the repository root.

```bash
blood run transfer.main
```

To use the library in your own Blood project, install the `bevm` package. See the [example project](examples/embed).

```bash
blood pkg add github:mazshakibaii/bevm@v0.2.0 --path core/bevm
```

[Get started](https://bevm.aorta.network/quickstart) · [Library API](https://bevm.aorta.network/api) · [Build from source](docs/build.md)

## What's included

- Legacy and type 1–4 transactions under the rules of the fork that you choose. That is Osaka unless you set another, and the chain ID is 1.
- [State loaded as it is needed](https://bevm.aorta.network/state#loading-on-demand), [observers](https://bevm.aorta.network/transactions#watch-a-transaction) that see each instruction and call, and [simulations](https://bevm.aorta.network/transactions#simulate-a-transaction) that skip chosen checks.
- A block's [system calls](https://bevm.aorta.network/transactions#system-calls) and Amsterdam's [block access list](https://bevm.aorta.network/transactions#block-access-lists).
- After v0.2.0, [whole blocks](https://bevm.aorta.network/blocks) from Paris to Amsterdam: `bevm_block.run_block` runs a block from its bytes, compares the results with its header and takes a refused block back.
- An optional [standalone program](docs/standalone.md) that executes signed transaction bytes in one process, without Python or Rust.
- An optional package, [`bevm_native`](docs/standalone.md#use-from-blood), that gives your own Blood program all 18 precompiles and signer recovery. It runs only on x86-64 Linux with glibc 2.38 or later, such as Ubuntu 24.04. After v0.2.0 it also needs an x86-64-v3 processor, which Blood builds for by default. It contains a prebuilt binary that you have to trust or [rebuild](standalone/bevm_native/README.md#the-archive). Security fixes in its libraries reach you only through a new commit.
- Nested calls, contract creation, reverts, refunds, transient storage and EIP-7702 delegation.
- All precompiles of each fork, 18 on Osaka, through a [Rust backend](docs/precompiles.md). The [fixture runner](adapters/tx/README.md) uses Python to recover signers.
- A distinct `unsupported` result for missing inputs or engine limits. Callers can distinguish these cases from invalid transactions and execution reverts.

**Upgrading from v0.1.1?** Most code compiles as it is. A `match` on `bevm.Fork` needs a default arm, because the type now names every fork, and `bevm_native.signed_tx` leaves more rules to the engine. See the [v0.2.0 notes](docs/releases/v0.2.0.md#upgrading).

**Building a `Tx` yourself?** After v0.2.0, every `tx_apply` function refuses fields of another transaction type with `TxUnsupported`, such as an access list on type 0. v0.2.0 ran them. [See which fields each type may have](https://bevm.aorta.network/transactions#fields-of-another-type).

**Using precompiles from Blood?** Create a `bevm.Native` with `Native.off()` or `Native.with_answers()`. Code that lists its fields needs `in_process` and `fault` from v0.1.0 on.

**Running blob transactions on another fork, or on recent mainnet blocks?** `bevm.blob_price` always uses the fraction that Prague and Osaka started with. On Cancun and Amsterdam, pass `bevm.CANCUN_BLOB_FRACTION` or `bevm.AMSTERDAM_BLOB_FRACTION` to `bevm.blob_price_with`. Mainnet has raised the blob update fraction twice since Osaka. For those blocks, pass the new fraction to it, or `--blob-fraction` to the standalone program. See the [v0.2.0 notes](docs/releases/v0.2.0.md#blob-prices) for each value.

**Granting capabilities to `bevm` or `eth_tx`?** From v0.1.0 on neither library asks for any, so you can remove `--caps Env,Stdio` and `caps`. Their programs moved to packages of their own. Build `bevm-frame` from `bevm_frame.cli.main` and `eth-tx` from `eth_tx_cli.cli.main`. Both work as before. After v0.2.0 the same holds for `eth_trie`, and `eth-trie` is built from `eth_trie_cli.cli.main`.

**Upgrading a frame integration?** Direct constructors now need the `scanned` field. The jump destination cache covers only the scanned prefix. See the [migration notes](evidence/performance/build.md#framestarts-and-framescanned).

## Performance

After v0.2.0, BEVM ran a mixed block of 256 synthetic transactions in **0.74 ms**. REVM, built for speed with the compiler settings, allocator and hashing of a Reth release, took **0.87 ms**, so BEVM was **1.17×** as fast. On a token swap it was 1.06× as fast. [Compare both REVM builds](evidence/benchmarks-fast-revm/report.md).

v0.2.0 itself was only timed against a REVM that wasn't built for speed, which makes its speedups larger. A faster build of REVM runs the mixed block 1.55× as fast as that one. Both engines matched Geth on gas, logs, state roots and receipt roots.

| Workload | BEVM v0.2.0 (Blood) | REVM, not built for speed (Rust) | BEVM speedup |
|---|---:|---:|---:|
| ETH transfer | 0.38 µs | 0.91 µs | 2.41× |
| ERC-20 transfer | 1.94 µs | 2.91 µs | 1.50× |
| Token swap | 9.88 µs | 13.69 µs | 1.38× |
| Mixed block | 0.80 ms | 1.35 ms | 1.70× |

Each speedup is the median of 36 paired ratios on one x86-64 VM. The timer covered transaction checks, execution and in-memory commits. It excluded signature recovery, block validation and trie roots. [Reproduce the benchmarks](evidence/benchmarks-v0.2.0/report.md).

## Test coverage

| Check | Result |
|---|---:|
| Osaka state tests, including 815 invalid transactions | 14,664 / 14,664 |
| [Amsterdam](evidence/amsterdam-parity/report.md) state tests | 16,907 / 16,907 |
| [Frontier to Prague](evidence/older-forks-parity/report.md) state tests, 13 forks | 51,976 / 51,988 |
| [Block tests](evidence/block-parity/report.md) from Paris to Amsterdam, after v0.2.0 | 83,611 / 83,611 |
| Osaka transaction decoding tests | 94 / 94 |
| Standalone frames compared with REVM | 235 / 235 |

The [standalone program](docs/standalone.md) passes the same state tests. The other 12 state tests are one test on 12 forks. It needs a block hash that its file doesn't give, so BEVM answers `unsupported`.

The [verification report](evidence/release-readiness/report.md) records the tested revisions and [binary hashes](evidence/release-readiness/engine.sha256). See the [fixture breakdown](https://bevm.aorta.network/verification) or [run the suite](docs/evm-replay.md).

## Where it fits

BEVM is experimental. Use synthetic data. The library executes transactions and, after v0.2.0, checks whole blocks. It leaves building blocks, choosing between chains, networking, consensus and persistent storage to the host. v0.2.0 itself also leaves block validation to the host. [Fork support and limits](https://bevm.aorta.network/support) covers blob handling, precompiles and untested cases.

For production use, we would want independent security review, sustained differential fuzzing, broader fixture coverage and repeatable benchmarks on representative workloads across machines. BEVM and REVM share precompile arithmetic, so agreement between them cannot independently validate that code.
