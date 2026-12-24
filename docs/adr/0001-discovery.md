# ADR 0001 · Keep execution, client and native investment separate

Accepted for discovery on 24 December 2026.

## Context

The desired outcome is one traceable trade from order entry to a reconcilable settlement receipt. A new language, client, ledger and guest runtime would otherwise be evaluated as a single investment.

## Decision

Fund eight timeboxed experiments with a combined ceiling of ten person-days. Keep the Ethereum-compatible execution library, networked client and optional native runtime separately gated. Use pinned REVM and ordinary EVM contracts as baselines. Keep the Ethereum profile free of proprietary state transitions. Start with synthetic assets and a single writer. Compare external authority and recovery options before choosing any production route.

## Consequences

A negative result can stop one track without blocking the others. Require an explicit G5 before designing a native interpreter, G6 before picking authoritative finality and G7 before native pilot writes. No gate is approved by this ADR. See [the full roadmap](../../parity/BEVM-Handover.md).
