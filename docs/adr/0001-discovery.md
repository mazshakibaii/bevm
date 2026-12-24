# ADR 0001 · Separate the execution library, client and native runtime

## Context

A program that runs Ethereum transactions against supplied state can work without a network, consensus client or persistent database.

## Decision

Keep BEVM focused on Ethereum execution. Beth is a proposal for a networked client around BEVM. BloodVM is a separate proposal for a native guest runtime. Neither changes Ethereum fork rules or adds proprietary state transitions to BEVM.

## Consequences

Applications can embed BEVM directly. Compare its results against pinned Ethereum fixtures and use REVM for differential testing.

[Original discovery record, 24 December 2026](https://github.com/mazshakibaii/bevm/blob/5efd4ede4630aa223a652bde003d4701838e40d5/docs/adr/0001-discovery.md)
