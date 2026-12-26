# Native precompiles

The engine has no precompile arithmetic of its own. The optional package [`bevm_pure`](adr/0008-pure-blood-precompiles.md) answers `0x02` to `0x05` and `0x09` in Blood, and treats any other address as a host fault. The engine can hand the precompiles of the fork to an outside backend: four on Frontier, and 18 on Osaka and Amsterdam, at `0x01` to `0x11` and `0x100`. Without one they are `unsupported`.

Before Osaka the engine prices `0x01` to `0x08` itself and asks with 2^64 - 1 gas. It asks only a backend in the process for `0x02`, and otherwise computes that hash itself. With that much gas a backend must not apply Osaka's limit of 1,024 bytes to MODEXP. See [ADR 0014](adr/0014-forks-before-osaka.md).

```text
blood.py  ->  bridge.py  ->  bevm-tx --native          Blood: dispatch, gas, value, rollback, state
                         ->  native-precompile         revm-precompile only: one address, gas and input per call
```

1. Blood runs a case. At a precompile call with no matching answer it stops, undoes everything and replies `pending` with the address, gas and computed input.
2. The bridge asks the backend and runs the **whole case again** from its original prestate with every answer so far.
3. An answer applies only to exactly the same address, gas and input. [ADR 0003](adr/0003-precompiles-by-restart.md) says why it works this way. This repeats until the case ends or a limit is reached.

`bevm-tx` without `--native`, and the bridge without `--backend`, report precompile calls as `unsupported`. In Blood, use `tx_apply_with` or `execute_calls_with` and a `Native`. After an unsupported result, `native.pending` holds the request. The plain functions pass `Native.off()`. `tx_apply_direct` takes the answers from a [linked backend](standalone.md#use-from-blood).

The optional [standalone program](standalone.md#precompiles) answers the calls in its own process instead. The rest of this page is about the backend.

## Outcomes

| Backend | Blood |
|---|---|
| `done` | The call succeeds and the output is copied. The charge is `gasUsed`, or before Osaka the engine's own price for `0x01` to `0x08` |
| `halted`, out of gas included | The call fails and loses all its gas. Its value transfer is undone. A MODEXP before Osaka can't fail, so there the case is `unsupported` |
| `unsupported`, or a limit below | The case is `unsupported`, never an EVM result |
| `error` | The case is `error`, never an EVM result |
| Crash, timeout, bad or missing reply | The bridge exits 2 with no replies |

## Limits

Per call: 4 MiB of input and, from Osaka on, 16,777,216 gas. Per case: 1,024 answers and 64 MiB of input and output. The bridge allows the 1,025 engine runs those answers need. All rounds of a batch share 55 seconds.

| Reached | Reply |
|---|---|
| Answers | `unsupported`. Blood refuses request 1,025 itself, with the call's opcode as the reason. If an engine still asks in run 1,025, the bridge says `precompile rounds` |
| Bytes | `unsupported`, `precompile bytes` from the bridge or the opcode from Blood |
| Time | The bridge exits 2 with no replies for the batch. `corpus_score.py` then splits it |
| A repeated request that already has its answer | The bridge exits 2. The case made no progress |

Blood asks for one call at a time, so even independent calls take one run each, and the work grows with the square of the number of calls. A case at the answer limit takes a few seconds, so many of them in one batch can run out of time. A bridge limit below Blood's only refuses cases that Blood can finish.

## Trust

- The bridge and the backend are trusted. Blood checks an answer's shape and that `gasUsed` is within the gas, not the arithmetic.
- REVM uses the same library. Agreement between Blood and REVM **says nothing about the precompile arithmetic**. The EELS fixtures are the independent check.
- Replay suits tests. It costs an extra run for each dependent call and is not a production design.

The [backend README](../adapters/precompile/README.md) gives its protocol and vectors, and the [report](../evidence/precompiles/report.md) the results.
