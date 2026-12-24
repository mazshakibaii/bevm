# BEVM

[![Verification](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml/badge.svg)](https://github.com/mazshakibaii/bevm/actions/workflows/boat.yml) · [Handover](parity/BEVM-Handover.md) · [Discovery queue](discovery/README.md) · [Issues](https://github.com/mazshakibaii/bevm/issues) · [Codex instructions](AGENTS.md)

**First decision** — Can an Ethereum execution engine written in Blood justify replacing REVM in a financial infrastructure stack? We will test that independently of the decision to build a client or a new runtime.

| Product | Scope | Adoption test |
|---|---|---|
| BEVM | Ethereum-equivalent library | Pinned Ethereum parity plus a measured performance or assurance advantage over REVM |
| Beth | Optional networked execution client | A concrete operator need beyond existing Geth or Reth deployments |
| BloodVM | Optional native financial runtime | A hard requirement ordinary contracts and a fixed host module cannot meet |

**Status** — Discovery. The compiler probe, test harnesses and bounded settlement model run today. All nine investment gates are open. No BEVM implementation, real comparative timings or production authority is claimed.

## Start with issue #1

Read [AGENTS.md](AGENTS.md) and [S01](https://github.com/mazshakibaii/bevm/issues/1). Use the [offline copy](discovery/S01.md) if the worker has no GitHub access. The first deliverable is a testable contract for one synthetic trade and an acceptance sheet with honest assumptions.

```bash
bash tools/ci/verify.sh
# Host with GitHub CLI access
python3 tools/slices.py ready
# Linux toolchain check
bash tools/blood/check.sh
```

The [eight experiments](discovery/README.md) share ten person-days. After S01, the compiler, contract and finality tracks can proceed independently. Use one issue per branch. [Boat setup](docs/agents/boat.md) covers a private Codex sandbox, reviewed briefs, collection and the CI runner selector.

## Navigate the repository

- [Engineering handover](parity/BEVM-Handover.md) covers the product boundaries, investment gates, ownership, native activation and settlement architecture.
- [Parity kit](parity/README.md) contains 105 work items, 235 local smoke vectors and a pinned inventory for the official EELS release. Download [the checklist](parity/BEVM-Checklist.html) and open it locally for interactive filtering and review marks.
- [REVM benchmark guide](parity/docs/Benchmark.md) specifies the paired timing and correctness protocol. [Evidence templates](parity/evidence/) keep experiments comparable.
- [Build guide](docs/build.md), [glossary](GLOSSARY.md) and [architecture decisions](docs/adr/) define the shared conventions. [Pinned skills](third_party/README.md) travel with the checkout.
- [Verification](.github/workflows/boat.yml) checks pull requests, integration branches and main. Successful main pushes produce a private source archive with revision and checksums. No deployment is configured.
