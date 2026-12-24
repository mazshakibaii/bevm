# BEVM

[![Verification](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml/badge.svg)](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml) · [Get started](#get-started) · [Inside the engine](#inside-the-engine) · [Benchmarks](evidence/performance/revm.md) · [Build guide](docs/build.md)

**An Ethereum Virtual Machine written in [Blood](https://github.com/anomalyco/blood).** Give BEVM a signed transaction and some starting state. It runs the contract, accounts for every unit of gas, and tells you what changed.

We ran the entire frozen Osaka state suite. **14,664 cases passed out of 14,664.** That includes 815 transactions the engine was supposed to reject. Sometimes the right answer really is no.

## Blood can move

On a 1,000-turn sum-of-squares loop, **BEVM took 26% less time than [REVM](https://github.com/bluealloy/revm)**. Blood also finished ahead on the other three frames we timed. Four synthetic programs, one machine. We haven’t raced a whole block yet.

[See the head-to-head results](evidence/performance/revm.md) · [How we sped up the interpreter](evidence/performance/report.md)

> BEVM is experimental. Use synthetic data. The [coverage notes](RELEASE_NOTES.md#test-coverage) explain exactly what passed and what’s still open.

## Get started

### Life, the universe, and 16 gas

Let’s run a tiny contract that returns **42**. You’ll need Bash on Linux x86-64-v3 with Git, curl, jq, Clang 18 and libLLVM 20.1. The setup script downloads and verifies Blood 0.0.21. You can skip the fixture download for this one.

```bash
git clone https://github.com/mazshakibaii/bevm.git
cd bevm

work=$(mktemp -d)
source adapters/blood-env.sh
blood_env "$work"
"$blood" build bevm.cli.main --release -o "$work/bevm-frame"

frame='{"id":"answer","fork":"Osaka","code":"0x602a5f5260205ff3","gas":16}'
echo "$frame" | "$work/bevm-frame"
```

Look at the last byte. `0x2a` is 42, padded to a full 256-bit word.

```json
{"id":"answer","status":"success","gasLeft":0,"output":"0x000000000000000000000000000000000000000000000000000000000000002a"}
```

The program pushes 42 onto the stack, stores it at memory offset zero, then returns 32 bytes. Watch it happen one instruction at a time. Then give it one less unit of gas.

```bash
echo "$frame" | "$work/bevm-frame" --trace
echo "$frame" | jq -c '.gas = 15' | "$work/bevm-frame" --trace | tail -1
```

At 15 gas, the answer to life, the universe, and everything is `Halt.OutOfGas`.

### Run the full Osaka suite

For the full replay, check the [prerequisites](docs/evm-replay.md#prerequisites) first. The first run downloads about 945 MB of fixtures. Start a fresh Bash shell in the repository root.

```bash
work=$(mktemp -d)
bash tools/evm/prepare.sh "$work/tools"
source "$work/tools/env"
bash evidence/sprint/replay.sh "$work/replay"
```

The [verified run](evidence/performance/revm.md#replay-with-precompiles) also passed **94 transaction decoding cases** and matched REVM on **235 individual frames**.

## Inside the engine

| Curious about… | Start here |
|---|---|
| How the interpreter caches the top stack word | [Interpreter](core/bevm/run.blood) · [Single-step execution](core/bevm/frame.blood) |
| What happens when a contract calls another contract and it reverts | [Calls](core/bevm/calls.blood) · [Host API](docs/host-api.md) |
| How signed bytes turn into state changes | [Transaction decoder](core/eth_tx) · [Execution](core/bevm_tx) · [State roots](core/eth_trie) |
| Which parts use Python and Rust | [Python sender recovery](adapters/tx/README.md) · [Rust precompiles](docs/precompiles.md) |

BEVM is the execution library. [Beth and BloodVM](GLOSSARY.md) are separate ideas for a networked client and a native runtime.

## Hack on BEVM

- [Build and test locally](docs/build.md). Rebuilding several tools after every edit? [Give each one its own warm cache](evidence/performance/build.md#use).
- [Read the handover](parity/BEVM-Handover.md), [draft release notes](RELEASE_NOTES.md) or [design decisions](docs/adr/).
- [Pick an issue](https://github.com/mazshakibaii/bevm/issues) · [Agent guide](AGENTS.md) · [Boat runbook](docs/agents/boat.md)
