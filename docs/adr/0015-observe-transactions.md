# ADR 0015 · An observer is a value with a trait

26 December 2026, for #86.

## Context

A caller could step through one frame with `Frame.step_in`, but not follow a transaction into its calls. Call tracers, gas profilers and debuggers need every instruction, call, creation, log and self-destruct. Watching must not change a result, and a caller who doesn't watch must not pay for it.

## Decision

[`Observer`](../../core/bevm/observe.blood) is a trait with five functions: `step`, `start`, `end`, `log` and `selfdestruct`. Each does nothing unless the caller writes it. `tx_apply_observed` is `tx_apply_on_demand` with one more argument, `mut o`, a value of the caller's own type.

An observed run takes the reference step for every instruction ([ADR 0002](0002-reference-step-and-fast-path.md)), so none goes by unseen. Blood compiles the code once for each observer type. For everyone else that type is the private `Unwatched`, and what would call it is left out at compile time.

| | A trait on the caller's value (chosen) | A service in scope, like `NativeBackend` | A closure | A list of events, returned at the end |
|---|---|---|---|---|
| **How it collects** | In its own fields | A layer can't borrow a `mut` value, so it needs a shared value behind a lock, taken for each event | In what it captures | The engine does |
| **On Blood's VM test engine** | Runs | Refused: "host effects require native execution" | Runs | Runs |
| **Switched off** | At compile time | At compile time | Needs a flag that is read while running | Needs a flag |
| **Reading the stack and memory** | Lent, without a copy | Lent, without a copy | Lent, without a copy | A copy for each instruction |
| **Several events** | One function each, and each can be left out | The same | One function that takes them all | One type for them all |
| **Private functions of the engine** | Five take one more argument | Only their `needs` change | As for the trait | As for the trait |

The first three were built as small programs. The service was the expected answer, because `NativeBackend` and `StateSource` are services. But those two answer questions, and an observer collects. The lock and the VM decided it.

**One function covers every combination.** `tx_apply_observed` needs both services. A caller without a source provides `StateSource.Absent`, and one without precompiles provides `NativeBackend.Absent` and passes `Native.off()`. A function for each combination would make four now, and eight with the next service.

## What an observer sees

- **`step` comes before the instruction**, also before one that fails, and before the `STOP` after the end of the code. What an instruction cost is the difference between two steps, with the calls between them taken out.
- **Every `start` has one `end`, and they nest.** That includes calls and creations that never run: too deep, without the balance, a nonce at its limit, or a taken address. `Ending` says which. After `Unsupported`, every open call ends, from the inside out.
- **Depth is 0 for the transaction's own frame.** EIP-3155 counts it as 1.
- **A log is shown when it is made.** If a caller fails later, the log is undone, so an observer that wants the final logs has to drop those of failed calls, or read the receipt.
- **A refused transaction shows nothing.** The same goes for an Amsterdam transaction that can't pay for what comes before its first frame.
- **After `TxUnsupported`, what was seen has to be dropped.** A run with `Native.with_answers` starts again for each missing answer, and shows everything again.

## What it doesn't see

- **The transfer log of a call to a precompile that fails.** The specification makes that log and undoes it at once, and so does the engine before it returns.
- **A creation that can't pay for its new account on Amsterdam.** The creator fails, and nothing starts.
- **Why a precompile failed.** Any failure is `OutOfGas`.
- **System calls**, and frames run with `execute_calls`. Nobody has asked for those.
- **The account whose code runs** under EIP-7702. `CallStart.to` is the account that the call names.

An observer can't change the run. It gets no `mut` access to the frame or the state.

## Compared with REVM and EIP-3155

Read from the source of REVM at `6b2e655b`, and compared on every case of both corpora in [the evidence](../../evidence/observed-transactions/report.md).

| | BEVM | REVM's `Inspector` |
|---|---|---|
| **After an instruction** | No event | `step_end` |
| **Changing the run** | Not possible | Hooks can change inputs, results and the interpreter |
| **`CREATE` refused for balance or nonce on Amsterdam** | A start and an end | Nothing. On Osaka it shows both |
| **`SELFDESTRUCT` to the account itself** | Shown | Not shown if the account is older than the transaction |
| **Transfer log of a `SELFDESTRUCT` that can't pay** | Not made | Shown, then undone |
| **Value to a failing precompile on Amsterdam** | No log | The log is shown, then undone |

`Step` has all that an [EIP-3155](https://eips.ethereum.org/EIPS/eip-3155) line needs: `pc`, `op`, `gas`, `memSize`, `stack`, `returnData` and `refund`. `depth` needs one added, and `gasCost` comes from the next event. BEVM doesn't write that format itself.

## Consequences

- Passing the observer through the engine changed what the compiler inlines, and the workloads took up to about 5% more instructions. `@inline(always)` on `State.slot`, `State.warm_slot` and `run_newest` brought them below where they were. An unrelated change can move this again, so count after a merge.
- An observed run is slower than the fast path. How much was not measured.
- `watch_call` and `watch_create` work out from the outside why nothing ran, because `start` and `start_create` don't say. If those two get a new reason, these have to learn it.
- The state gas in a `CallEnd` is what the call has left. What the caller then repays or gets back shows in its next `Step`, so a profiler can't add these events up.
