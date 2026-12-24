# ADR 0008 · Precompiles in Blood alone, from independent packages

24 December 2026. It adds a second in-process backend beside [ADR 0005](0005-standalone-links-native-libraries.md) and replaces nothing in it.

## Context

A program that uses BEVM as a library has two ways to run a precompile: [restart the case](0003-precompiles-by-restart.md) with a helper program, or link C and C++ libraries as the standalone program does. A contract that only hashes should need neither. Blood's `std.crypto` already has SHA-256, but neither RIPEMD-160, nor modular exponentiation, nor the BLAKE2b compression function with a free number of rounds, which EIP-152 needs.

## Decision

- **Primitives are packages of their own.** [core/eth_hash](../../core/eth_hash) holds RIPEMD-160 and BLAKE2 F. It knows nothing about Ethereum's gas. [core/eth_modexp](../../core/eth_modexp) holds MODEXP with its gas and length rules. Both depend only on `std`, know nothing about BEVM and can move to their own repositories.
- **`bevm_pure` is their first consumer.** [core/bevm_pure](../../core/bevm_pure/pure.blood) provides a `NativeBackend` layer with the gas, length and failure rules of Osaka. It links nothing, so any `main` can use it: `provide { bevm_pure.Pure }` around `bevm.tx_apply_direct`, with the `Native` of `bevm_pure.native()`. [example.blood](../../core/bevm_pure/example.blood) is a whole program.
- **It answers `0x02` SHA-256, `0x03` RIPEMD-160, `0x04` identity, `0x05` MODEXP and `0x09` BLAKE2 F.** Every other address is a host fault, never an EVM result, as [ADR 0004](0004-unsupported-is-not-a-result.md) requires. The run ends as `TxUnsupported` with `native.fault` set.
- **Expected values come from publications** or from Python's hashlib and `pow`, never from an engine or this code.

## Consequences

- ADR 0005 says that the project writes no cryptographic arithmetic. That still holds for the standalone program. Here the project does write it, and has to maintain it.
- **Nobody has reviewed this code, and it is not constant-time.** Precompile inputs are public. Do not use the packages for secrets. Blood's own `std.crypto` is unaudited too.
- A bug can no longer corrupt memory through a C library, but it can still give a wrong result. The vectors use every entry of the tables.
- A program needs another backend for the remaining addresses. A new one becomes an arm in `Pure`, with its primitive in a package of its own.
- [experiments/pure-hashes](../../experiments/pure-hashes/measure.py) can time this backend against the linked libraries. [experiments/modexp](../../experiments/modexp/bench.py) does the same for MODEXP. There are no figures yet.
