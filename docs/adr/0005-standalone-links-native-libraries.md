# ADR 0005 · The standalone program links native libraries

24 December 2026, for #72. It adds to [ADR 0003](0003-precompiles-by-restart.md) and replaces nothing in it.

## Context

ADR 0003 keeps foreign code out of the engine. A precompile call therefore ends the run, and a bridge restarts the case with the answer. Running signed bytes also takes a Python driver for the signatures and a Rust program for the arithmetic. ADR 0003 left embedding as a new decision.

## Decision

An opt-in program, built by [standalone/build.sh](../../standalone/build.sh), joins the engine with Blood bindings to established C and C++ libraries. A precompile call gets its answer in the same process and the transaction goes on.

- **Blood keeps the Ethereum rules.** Gas, input lengths, padding and rollback are Blood. C and C++ code only adapts the libraries. The project writes no cryptographic arithmetic.
- **A fault is not an EVM result.** If a library fails for a reason of its own, the reply is `error`. It never becomes a failed call or an invalid transaction.
- **The packages in `core/` link nothing.** The engine asks a Blood service, `NativeBackend`, that answers nothing unless a program's `main` provides a linked one. The standalone build adds that one in a temporary workspace, so the library API, the replay and their binaries stay free of the native code.

## Consequences

- The work no longer grows with the square of the number of precompile calls.
- A memory error in a linked library can now corrupt the engine. The restart design does not have this risk.
- The replay through Python and Rust stays, as a comparison with separate drivers. blst and c-kzg occur on both sides, so only the EELS fixtures are independent evidence for them.
- Each library needs an owner for updates, a pin and its licence notice before anyone distributes the binary.
