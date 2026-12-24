# Native precompiles

Blood has no precompile arithmetic of its own. On Osaka it can hand the 18 precompiles, `0x01` to `0x11` and `0x100`, to an outside backend. Without one they stay `unsupported`, as before. Prague always does.

```text
blood.py  ->  bridge.py  ->  bevm-tx --native          Blood: dispatch, gas, value, rollback, state
                         ->  native-precompile         revm-precompile only: one address, gas and input per call
```

1. Blood runs a case. At a precompile call with no matching answer it stops, undoes everything and replies `pending` with the address, gas and computed input.
2. The bridge asks the backend and runs the **whole case again** from its original prestate with every answer so far.
3. An answer applies only to exactly the same address, gas and input. This repeats until the case ends or a limit is reached.

`bevm-tx` without `--native`, and the bridge without `--backend`, give today's replies. In Blood, use `tx_apply_with` or `execute_calls_with` and a `Native`. After an unsupported result, `native.pending` holds the request. The plain functions pass `Native.off()`.

## Outcomes

| Backend | Blood |
|---|---|
| `done` | The call succeeds, `gasUsed` is charged and the output is copied |
| `halted`, out of gas included | The call fails and loses all its gas. Its value transfer is undone |
| `unsupported`, or a limit below | The case is `unsupported`, never an EVM result |
| `error` | The case is `error`, never an EVM result |
| Crash, timeout, bad or missing reply | The bridge exits 2 with no replies |

## Limits

Per call: 4 MiB of input and 16,777,216 gas. Per case: 1,024 answers, 64 MiB of input and output, and 64 engine runs in the bridge, so at most 63 answers there. All rounds share 55 seconds.

## Trust

- The bridge and the backend are trusted. Blood checks an answer's shape and that `gasUsed` is within the gas, not the arithmetic.
- REVM uses the same library. Agreement between Blood and REVM **says nothing about the precompile arithmetic**. The EELS fixtures are the independent check.
- Replay suits tests. It costs an extra run for each dependent call and is not a production design.

The [backend README](../adapters/precompile/README.md) gives its protocol and vectors, and the [report](../evidence/precompiles/report.md) the results.
