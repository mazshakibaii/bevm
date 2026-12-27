<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/art/bevm-dark.png">
    <img alt="BEVM" src="docs/art/bevm-light.png" width="480">
  </picture>
</h1>

[Documentation](https://bevm.aorta.network/) · [Get started](#get-started) · [Benchmarks](#benchmarks) · [Inside the engine](#inside-the-engine) · [Release notes](RELEASE_NOTES.md) · [Build guide](docs/build.md) · [CI](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml)

**BEVM is an Ethereum Virtual Machine written in [Blood](https://github.com/anomalyco/blood).** Run a transaction on any mainnet fork, inspect the changes, or step through the bytecode one instruction at a time.

It passes the Ethereum specification's state tests:

| Fork | Tests passed |
|---|---:|
| [Frontier to Prague](evidence/older-forks-parity/report.md), 13 forks | 51,976 / 51,988 |
| [Osaka](evidence/transactions/performance/report.md#checks) | 14,664 / 14,664 |
| [Amsterdam](evidence/amsterdam-parity/report.md), Ethereum's next fork | 16,907 / 16,907 |

It also passes [all 83,611 block tests](evidence/block-parity/report.md) from Paris to Amsterdam. That is newer than v0.2.0.

The other 12 state tests are one test on 12 forks. It needs a block hash that its file doesn't give, so BEVM answers `unsupported`.

We recommend BEVM for simulation, tracing and testing in Blood. It is experimental, so use synthetic data. [Scope and limits](RELEASE_NOTES.md#where-it-fits)

## Get started

With Blood 0.0.24 installed, run the example from the repository root.

```bash
blood run transfer.main
```

```text
Bob received 1 ETH
Gas used: 21000
```

This is the part that runs the transaction.

```blood
let tx = transfer(alice, bob, 1 * ETH)
let receipt = bevm.tx_apply(tx, mut env, mut state)?

std.sys.Stdio.write_out("Bob received ${balance(state, bob)? / ETH} ETH\n")?
std.sys.Stdio.write_out("Gas used: ${receipt.gas_used}\n")?
```

[`tx_apply`](core/bevm/tx_apply.blood) checks the transaction, updates `state` in place and returns a receipt. The [full example](core/transfer/transfer.blood) sets up the accounts, block and transaction.

<details>
<summary>Install what you need and run it from a fresh clone</summary>

On Linux x86-64-v3, install Bash, Git, curl, jq, Clang 18 and libLLVM 20.1. The setup script downloads and verifies Blood 0.0.24.

```bash
git clone https://github.com/mazshakibaii/bevm.git
cd bevm
(
  source adapters/blood-env.sh
  blood_env "$(mktemp -d)"
  "$blood" run transfer.main
)
```

</details>

### What else it can do

| If you want to | Use |
|---|---|
| Run a transaction on another fork than Osaka | [`env.fork`](https://bevm.aorta.network/support#forks) |
| Load accounts and storage only when a transaction needs them | [`tx_apply_on_demand`](https://bevm.aorta.network/state#loading-on-demand) |
| See each instruction, call and log as it happens | [`tx_apply_observed`](https://bevm.aorta.network/transactions#watch-a-transaction) |
| Estimate gas for an account that couldn't pay | [`tx.skip`](https://bevm.aorta.network/transactions#simulate-a-transaction) |
| Run a whole block and check it against its header, after v0.2.0 | [`run_block`](https://bevm.aorta.network/blocks) |
| Run a block's system calls, or build Amsterdam's block access list | [`system_call` and `BlockAccessList`](https://bevm.aorta.network/transactions#several-transactions-in-one-block) |

### Install it in your project

In the directory of your own Blood project:

```bash
blood pkg add github:mazshakibaii/bevm@v0.2.0 --path core/bevm
```

This installs the [release tag](https://github.com/mazshakibaii/bevm/tags), and `package.lock` records its commit. The [example project](examples/embed) runs the same transfer from outside this repository.

For contracts that call hash or MODEXP precompiles, add the optional [`bevm_pure`](core/bevm_pure/README.md) backend. It is written in Blood, and nobody has reviewed its arithmetic yet.

For all 18 precompiles and signer recovery, there is the optional [`bevm_native`](docs/standalone.md#use-from-blood) package. It runs only on x86-64 Linux with glibc 2.38 or later, such as Ubuntu 24.04. After v0.2.0 it also needs an x86-64-v3 processor, which Blood builds for by default. It contains a prebuilt binary of established C and C++ libraries, which you have to trust or [rebuild](standalone/bevm_native/README.md#the-archive). Security fixes in those libraries reach you only through a new commit of this repository.

### Run signed transactions

The optional [standalone program](docs/standalone.md) executes signed transaction bytes in one process, with sender recovery and all precompiles of each fork. It needs no Python or Rust. [`bevm diff`](docs/fork-diff.md) shows what a new fork changes for one transaction.

```bash
bash standalone/build.sh ./bevm-signed
./bevm-signed --chain-id 1337 < standalone/example.jsonl
```

## Benchmarks

BEVM executed the 256 transactions of a mixed block in **0.74 ms**. REVM, built for speed with the compiler settings, allocator and hashing of a Reth release, took **0.87 ms**. This BEVM is newer than v0.2.0 and not released yet. Both ran Osaka transactions and matched Geth on gas, logs and every account and slot.

| Workload | REVM, built for speed (Rust) | BEVM (Blood) | BEVM speedup |
|---|---:|---:|---:|
| ETH transfer | 0.71 µs | 0.36 µs | **1.99×** |
| ERC-20 transfer | 2.36 µs | 1.87 µs | **1.26×** |
| Token swap | 9.95 µs | 9.41 µs | **1.06×** |
| Mixed block, 256 transactions | 0.87 ms | 0.74 ms | **1.17×** |
| Same block, each user comes once | 1.00 ms | 0.83 ms | **1.21×** |
| Same, with 64 pools instead of one | 1.05 ms | 0.87 ms | **1.20×** |

**This table used to say 1.70× for the mixed block, because it compared v0.2.0 with a REVM that wasn't built for speed.** The faster build alone runs that block 1.55× as fast. Against the old build, this engine's speedup is 1.81×. [Both REVM builds compared](evidence/benchmarks-fast-revm/report.md#how-much-revms-build-is-worth)

The synthetic Osaka block mixes 64 ETH transfers, 128 ERC-20 transfers and 64 swaps through a constant-product pool. Each transaction sees the changes made by earlier ones. The timer includes transaction checks, execution and in-memory commits. Signature recovery, block validation, system calls, withdrawals and trie roots are outside it, so these are not block import times.

Times are medians on one x86-64 cloud VM, with Blood 0.0.24 and REVM 43.0.3. Speedups come from the median ratio of 36 paired runs, so they can differ from the ratio of the two times. Both engines remember recent hashes, and both start each run of a sequence without them. BEVM then finds 85% of the block's hashes in its table, and 61% and 55% in the last two rows. No row shows what happens when that is rare.

**On a whole block BEVM's lead is 4%, and it comes from a C library.** With signatures, receipts and roots, the mixed block took 10.50 ms against 10.93 ms, or 0.96 times as long. Most of that time is signatures. Both programs use libsecp256k1 0.4.1 for them, but only BEVM's copy is compiled for x86-64-v3. That REVM was built for speed too, with the same settings. The timed engine is the one before the [state tree](evidence/state-tree/report.md). [Whole-block results](evidence/signer-recovery/report.md)

**Peak memory for a whole block** was 5.7 MB for BEVM against 7.9 MB for the REVM program on the mixed block, and 12.9 MB against 34.9 MB with 10,000 more accounts. An Amsterdam block that reads 4,000 large contracts eight times took BEVM 478 MB, and the REVM program can't run it. These are synthetic blocks, each run once in a new process on one VM. The two programs use different allocators, and REVM's figures include its hash table of up to 16 MB. [Memory and slowest blocks](evidence/tail/report.md)

[Results, limits and reproduction](evidence/benchmarks-fast-revm/report.md) · [v0.2.0 against the older REVM build](evidence/benchmarks-v0.2.0/report.md) · [Engine before v0.2.0](evidence/benchmarks-0.0.22/report.md) · [Same workloads on Blood 0.0.21](evidence/transactions/performance/report.md) · [Earlier results, when REVM led](evidence/workloads/report.md) · [Solidity contracts](experiments/workloads/fixtures/contracts/Workload.sol)

<details>
<summary>Earlier test of standalone frames</summary>

These results are for a previous BEVM engine and have not been repeated. They cover individual frames without contract calls or storage, and include frame setup and REVM bytecode analysis. REVM was a third build here, for x86-64-v3 with thin LTO, 16 codegen units and overflow checks on. The first noise check failed and the planned retry passed.

| Program | REVM, third build (Rust) | BEVM (Blood) | BEVM speedup |
|---|---:|---:|---:|
| Sum of squares, 1,000 iterations | 42.66 µs | 31.91 µs | **1.36×** |
| Return 32 bytes | 169.5 ns | 89.5 ns | **1.85×** |
| Same program, one gas short | 153.2 ns | 54.0 ns | **2.81×** |
| Revert with 32 bytes of data | 165.8 ns | 89.3 ns | **1.81×** |

These speedups use 50 paired runs per program. [Frame results and build settings](evidence/performance/revm.md) · [Interpreter optimizations](evidence/performance/report.md)

</details>

## Run the Osaka and Amsterdam suites

Check the [replay prerequisites](docs/evm-replay.md#prerequisites), then run these commands from the repository root in a fresh Bash shell. The first run downloads about 945 MB of fixtures.

```bash
work=$(mktemp -d)
bash tools/evm/prepare.sh "$work/tools"
source "$work/tools/env"
bash evidence/sprint/replay.sh "$work/replay"
```

The [verified Osaka run](evidence/transactions/performance/report.md#checks) also passed **94 transaction decoding cases** and matched REVM on **235 individual frames**.

## Inside the engine

| Topic | Source |
|---|---|
| How the interpreter caches the top stack word | [Interpreter](core/bevm/run.blood) · [Single-step execution](core/bevm/frame.blood) |
| What happens when a contract calls another contract and it reverts | [Calls](core/bevm/calls.blood) · [Host API](docs/host-api.md) |
| How a whole block is checked, and taken back if it is invalid | [Blocks](core/bevm_block/run.blood) · [Decision](docs/adr/0017-whole-blocks.md) |
| How signed bytes turn into state changes | [Transaction decoder](core/eth_tx) · [Execution](core/bevm_tx) · [State roots](core/eth_trie) |
| Which parts of the replay use Python and Rust | [Python sender recovery](adapters/tx/README.md) · [Rust precompiles](docs/precompiles.md) |
| How the standalone program links native libraries | [Guide](docs/standalone.md) · [Decision](docs/adr/0005-standalone-links-native-libraries.md) · [Package](docs/adr/0007-native-backend-package.md) |

## Development

- [Build and test locally](docs/build.md). [Reuse build caches across edits](evidence/performance/build.md#use). [Render the logo in Blood](docs/art/).
- [Pick an issue](https://github.com/mazshakibaii/bevm/issues) · [Contributing](CONTRIBUTING.md) · [Design decisions](docs/adr/)

## License

BEVM is licensed under the [MIT License](LICENSE). [Third-party components](docs/dependencies.md) retain their own licences.
