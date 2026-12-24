# ADR 0003 · Precompiles come from outside, by restarting the case

In the engine since #35. Written down on 24 December 2026 for #55. It describes a decision the code already made and approves no gate.

## Context

Osaka has 18 precompiles, including pairings and BLS12-381. Blood 0.0.21 has no audited library for them, and its own cryptography packages are not meant for production. The prototype had to score the whole Osaka selection without a foreign-function boundary inside the engine.

## Decision

At a precompile call without a known answer the engine undoes everything and returns `pending` with the address, gas and input. [bridge.py](../../adapters/precompile/bridge.py) asks a separate Rust program built on REVM's pinned `revm-precompile`, then runs the whole case again with every answer so far. An answer counts only for the same address, gas and input. The [guide](../precompiles.md) has the protocol and limits.

## Consequences

- The engine stays free of foreign code and is a pure function of its input, so a run can be repeated exactly.
- **The work grows with the square of the number of precompile calls.** This suits tests. It is not a production design.
- **REVM is no check here,** because it uses the same library. Only the EELS fixtures are independent evidence for this arithmetic.
- Embedding needs a call in the same process and an independently checked implementation. That is a new decision for the execution lead, with its own ADR.
