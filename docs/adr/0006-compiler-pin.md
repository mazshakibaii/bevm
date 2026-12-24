# ADR 0006 · The compiler pin is separate from the frozen kit

24 December 2026.

## Context

The [parity kit](../../parity/README.md) records the Blood release it was made with, 0.0.21, in [baselines.json](../../parity/data/baselines.json). The kit is frozen. The installer refused any other version, so the engine could not take a new compiler without a change to the kit.

## Decision

[workspace.blood](../../workspace.blood) and the [installer](../../tools/blood/install.sh) pin the compiler that builds BEVM. `baselines.json` keeps the release of the original baseline, as history. The two may differ.

A new pin needs a whole [release verification](../release.md#verify), new [binary digests](../../evidence/release-readiness/engine.sha256) and a report, such as [the one for 0.0.22](../../evidence/toolchain-0.0.22/report.md).

## Consequences

- The kit's fixtures and their expected results stay the same, so results before and after an upgrade are comparable.
- Earlier reports name the compiler that they used. They are not rewritten.
