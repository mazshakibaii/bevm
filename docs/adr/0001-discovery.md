# ADR 0001 · Separate execution, client and native runtime

Accepted for discovery on 24 December 2026. [Original decision and rationale](https://github.com/mazshakibaii/bevm/blob/5efd4ede4630aa223a652bde003d4701838e40d5/docs/adr/0001-discovery.md).

## Scope

The discovery work evaluated three ideas separately. BEVM is the Ethereum execution library. Beth is a proposal for a networked client around BEVM. BloodVM is a separate proposal for a native guest runtime.

Applications can embed BEVM without either project. Ethereum execution follows the selected fork rules and excludes proprietary state transitions.
