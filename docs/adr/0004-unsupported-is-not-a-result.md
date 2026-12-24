# ADR 0004 · `unsupported` is never an Ethereum result

In the engine and adapters since the first frame slice. Written down on 24 December 2026 for #55. It describes a decision the code already made and approves no gate.

## Context

An incomplete engine meets inputs that it cannot judge. If it reports them as a revert or an invalid transaction, some of them match the expected result by luck, and the score hides the gap.

## Decision

Every outcome is one of these. The engine and the adapters keep them apart.

| Outcome | Meaning | Counts as a pass |
|---|---|---|
| Accepted, with success, revert or exception | What Ethereum does with the transaction or frame | If it equals the fixture |
| Rejected, with a reason | The transaction is invalid under Osaka | If the fixture expects that reason |
| `unsupported` | This engine or adapter cannot tell: missing prestate, an opcode or precompile without a host, a blob network wrapper, or an engine limit | Never |
| `error` | The harness or a helper program failed: crash, timeout or malformed reply | Never |

- **Unsupported stops the whole transaction and undoes it.** A caller must not push 0 for the call that ended this way.
- **Limits are ours.** `MEMORY_LIMIT` (64 MiB in a frame) and `CALL_HELD_LIMIT` (256 MiB across suspended frames) protect the host. Ethereum has no such limits.
- **Totals never shrink.** An unsupported case stays in the denominator. The strict replay accepts none.
- **Both engines must agree on it.** In the frame comparison an opcode that only one engine lacks is reported, and a frame that is unsupported in a trace must be unsupported without it.

## Consequences

A new opcode, fork or host feature starts as `unsupported` and moves to a result together with its tests. Raising a limit is a change of behaviour and needs a test on both sides of it. The same rule holds for test runs: a test that did not run is not a pass, which [strict.py](../../tools/release/strict.py) enforces.
