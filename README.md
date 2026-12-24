# BEVM

[Get started](#get-started) · [Benchmarks](#benchmarks) · [Inside the engine](#inside-the-engine) · [Build guide](docs/build.md) · [CI](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml)

**BEVM is an Ethereum Virtual Machine written in [Blood](https://github.com/anomalyco/blood).** Run a transaction against a starting state, inspect the changes, or step through the bytecode one instruction at a time.

BEVM passed **[14,664 of 14,664 Osaka state tests](evidence/transactions/performance/report.md#checks)**, including 815 cases that required rejecting an invalid transaction. The replay uses [Python for signer recovery](adapters/tx/README.md) and [Rust for precompiles](docs/precompiles.md).

> BEVM is experimental. Use synthetic data. [Test coverage](RELEASE_NOTES.md#test-coverage)

## Get started

This seven-byte program returns its own size. Run it in a single EVM frame with 100 gas.

```blood
let code: [u8; 7] = [0x38, 0x5f, 0x52, 0x60, 0x20, 0x5f, 0xf3]
let result = bevm.execute(.Osaka, code, 100)
```

`result.output` holds the number 7 as a 32-byte word. `result.gas_left` is 85.

If you’re coming from [REVM’s transaction example](https://github.com/bluealloy/revm#how-to-use), start with [`bevm.tx_apply`](core/bevm/tx_apply.blood). It validates a transaction, updates state in place and returns a receipt. Use `tx_apply_with` for precompiles.

<details>
<summary>Run the example and trace each instruction from the command line</summary>

On Linux x86-64-v3, install Bash, Git, curl, jq, Clang 18 and libLLVM 20.1. The setup script downloads and verifies Blood 0.0.21.

```bash
git clone https://github.com/mazshakibaii/bevm.git
cd bevm

work=$(mktemp -d)
source adapters/blood-env.sh
blood_env "$work"
"$blood" build bevm.cli.main --release -o "$work/bevm-frame"

frame='{"id":"size","fork":"Osaka","code":"0x385f5260205ff3","gas":100}'
echo "$frame" | "$work/bevm-frame"
echo "$frame" | "$work/bevm-frame" --trace
```

The first instruction, `CODESIZE` (`0x38`), pushes 7 onto the stack. The next trace line shows it in `top`.

</details>

## Benchmarks

BEVM was faster than REVM on all four transaction workloads in this test. It executed the 256 transactions of the mixed block in **0.77 ms**. REVM took **1.26 ms**. Both matched Geth on gas, logs, state roots and receipt roots.

| Workload | REVM (Rust) | BEVM (Blood) | BEVM speedup |
|---|---:|---:|---:|
| ETH transfer | 0.77 µs | 0.40 µs | **1.92×** |
| ERC-20 transfer | 2.47 µs | 1.87 µs | **1.33×** |
| Token swap | 12.42 µs | 9.16 µs | **1.34×** |
| Mixed block, 256 transactions | 1.26 ms | 0.77 ms | **1.62×** |

The synthetic Osaka block mixes 64 ETH transfers, 128 ERC-20 transfers and 64 swaps through a constant-product pool. Each transaction sees the changes made by earlier ones. The timer includes transaction checks, execution and in-memory commits. Signature recovery, block validation, system calls, withdrawals and trie roots are outside it, so these are not block import times.

Times are medians on one x86-64 machine. Speedups are medians of 36 paired runs, so they can differ from the ratio of the two times. BEVM remembers recent mapping-key hashes, which helps most when a block returns to the same accounts.

[Results, limits and reproduction](evidence/transactions/performance/report.md) · [Earlier results, when REVM led](evidence/workloads/report.md) · [Solidity contracts](experiments/workloads/fixtures/contracts/Workload.sol)

<details>
<summary>Earlier test of standalone frames</summary>

These results are for a previous BEVM engine and have not been repeated. They cover individual frames without contract calls or storage, and include frame setup and REVM bytecode analysis. The first noise check failed and the planned retry passed.

| Program | REVM (Rust) | BEVM (Blood) | BEVM speedup |
|---|---:|---:|---:|
| Sum of squares, 1,000 iterations | 42.66 µs | 31.91 µs | **1.36×** |
| Return 32 bytes | 169.5 ns | 89.5 ns | **1.85×** |
| Same program, one gas short | 153.2 ns | 54.0 ns | **2.81×** |
| Revert with 32 bytes of data | 165.8 ns | 89.3 ns | **1.81×** |

These speedups use 50 paired runs per program. [Frame results and build settings](evidence/performance/revm.md) · [Interpreter optimizations](evidence/performance/report.md)

</details>

## Run the full Osaka suite

Check the [replay prerequisites](docs/evm-replay.md#prerequisites), then run these commands from the repository root in a fresh Bash shell. The first run downloads about 945 MB of fixtures.

```bash
work=$(mktemp -d)
bash tools/evm/prepare.sh "$work/tools"
source "$work/tools/env"
bash evidence/sprint/replay.sh "$work/replay"
```

The [verified run](evidence/transactions/performance/report.md#checks) also passed **94 transaction decoding cases** and matched REVM on **235 individual frames**.

## Inside the engine

| Topic | Source |
|---|---|
| How the interpreter caches the top stack word | [Interpreter](core/bevm/run.blood) · [Single-step execution](core/bevm/frame.blood) |
| What happens when a contract calls another contract and it reverts | [Calls](core/bevm/calls.blood) · [Host API](docs/host-api.md) |
| How signed bytes turn into state changes | [Transaction decoder](core/eth_tx) · [Execution](core/bevm_tx) · [State roots](core/eth_trie) |
| Which parts use Python and Rust | [Python sender recovery](adapters/tx/README.md) · [Rust precompiles](docs/precompiles.md) |

BEVM is the execution library. [Beth and BloodVM](GLOSSARY.md) are separate ideas for a networked client and a native runtime.

## Development

- [Build and test locally](docs/build.md). [Reuse build caches across edits](evidence/performance/build.md#use).
- [Read the handover](parity/BEVM-Handover.md), [draft release notes](RELEASE_NOTES.md) or [design decisions](docs/adr/).
- [Pick an issue](https://github.com/mazshakibaii/bevm/issues) · [Agent guide](AGENTS.md) · [Boat runbook](docs/agents/boat.md)
