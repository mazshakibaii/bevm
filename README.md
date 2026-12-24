# BEVM

[![Verification](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml/badge.svg)](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml) · [Handover](parity/BEVM-Handover.md) · [Draft release notes](RELEASE_NOTES.md) · [Sprint report](evidence/sprint/report.md) · [Issues](https://github.com/mazshakibaii/bevm/issues) · [Agent instructions](AGENTS.md)

BEVM is a prototype Ethereum execution engine written in Blood. It runs signed transactions against supplied state for one pinned profile, Osaka. It is tested on frozen fixtures and is not a client.

## Status

The engine passes **all 14,664** frozen Osaka `state_test` cases from EELS `tests@v21.0.3`: 13,849 accepted and 815 invalid. It also passes the 94 Osaka `transaction_test` cases and the 235 kit smoke frames. The [sprint report](evidence/sprint/report.md) has the commands, hashes, failures and limits.

That is a result on one frozen selection. The [draft release notes](RELEASE_NOTES.md#test-coverage) list the test families, transaction types and gaps. It does not establish Ethereum equivalence.

**REVM remains the recommended default.** The optimized Blood interpreter took **26.3% less time than REVM** on a 1,000-turn arithmetic loop. The [direct comparison](evidence/performance/revm.md) covers four synthetic frames on one VM. Block throughput and production workloads remain unmeasured.

The [original study](evidence/comparison/report.md) used the earlier engine. The [optimization study](evidence/performance/report.md) compares the two Blood versions. Its [build guide](evidence/performance/build.md) also explains how to keep a separate cache per executable.

| Compared | Result |
|---|---|
| Optimized Blood against [REVM](https://github.com/bluealloy/revm) | Less time on all four frames in the controlled retry. The first attempt failed a noise check |
| Mistakes caught, Blood and Rust | The same 4 of 7 planted faults |
| Agent time on two small tasks | Rust was shorter each time |
| Clean build of those tasks | Rust 0.26 to 0.34 s, Blood 1.66 to 1.97 s. Blood also builds its standard library |
| Program size | Blood about 220 KB, Rust about 345 KB |

| Part | Where it runs |
|---|---|
| Frames, gas, state, calls, creation, transaction types 0 to 4 | Blood, [`bevm`](core/bevm) and [`bevm_tx`](core/bevm_tx) |
| Transaction decoding, state roots | Blood, [`eth_tx`](core/eth_tx) and [`eth_trie`](core/eth_trie) |
| Precompile arithmetic | [`native-precompile`](docs/precompiles.md), a separate Rust program around `revm-precompile`. Without it, precompile calls are `unsupported` |
| Sender recovery and fixture handling | Python, with pinned libraries |

Not here: block processing, consensus, networking, a database, blob proof checks on transactions, other fork profiles as a scored target, and arm64 or production testing.

## Quick start

Linux x86-64 with the [listed prerequisites](docs/evm-replay.md#prerequisites). The first run downloads a 945 MB fixture archive.

```bash
bash tools/ci/verify.sh                 # offline checks. Native tests skip without binaries

S=/tmp/bevm-env                         # absolute and outside the checkout
bash tools/evm/prepare.sh "$S"          # pinned compiler, fixtures, Python and Rust parts
. "$S/env"
bash evidence/sprint/replay.sh /tmp/bevm-replay   # builds, runs every case, fails on any gap
```

To work on the engine, read the [build guide](docs/build.md) and run `blood check`, `blood lint` and `blood test --engine vm` after sourcing the env. [Edit and rebuild times](evidence/sprint/build-loop.md) are measured.

## Decisions still open

| Product | Scope | Adoption test |
|---|---|---|
| BEVM | Ethereum execution library | Pinned Ethereum parity plus a measured performance or assurance advantage over REVM |
| Beth | Optional networked execution client | A concrete operator need beyond existing Geth or Reth deployments |
| BloodVM | Optional native financial runtime | A hard requirement ordinary contracts and a fixed host module cannot meet |

All nine investment gates are open and belong to their named owners. The [discovery packet](evidence/S08/report.md) recommended keeping REVM, holding [G0](evidence/S08/G0.md) and [stopping BEVM funding](evidence/S08/G1.md). The user later extended the prototype work only. Passing fixtures does not change those records.

## Find your way

- **Engine:** [frame host API](docs/host-api.md), [native precompiles](docs/precompiles.md), [transaction adapter](adapters/tx/README.md), [state adapter](adapters/state/README.md).
- **Release:** [draft notes](RELEASE_NOTES.md) with coverage and trust limits, and the [release process](docs/release.md).
- **Evidence:** [comparison](evidence/comparison/report.md), [replay](evidence/sprint/verify.md), [corpus and REVM baseline](evidence/osaka-corpus/report.md), [creation and typed transactions joined](evidence/deployment/integration.md), [precompiles](evidence/precompiles/report.md), [private archive hashes](evidence/sprint/archives.sha256).
- **Frozen inputs:** the [parity kit](parity/README.md) and its [benchmark protocol](parity/docs/Benchmark.md). Do not edit them.
- **Working here:** [agent instructions](AGENTS.md), [glossary](GLOSSARY.md), [decisions](docs/adr/), [Boat runbook](docs/agents/boat.md), [pinned skills](third_party/README.md) and the finished [discovery queue](discovery/README.md).
- **CI** runs the offline checks and the Blood VM tests, not the corpus. Pushes to main keep a private source archive. No deployment is configured.
