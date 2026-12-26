# ADR 0013 · A source in scope supplies state on demand

26 December 2026, for #85.

## Context

A caller had to list every account and slot that a transaction could need, before it ran. Nobody knows that list for a real transaction, so an embedder with a database had to guess, read `Missing`, and try again. The engine must ask for each value when it first needs it. Loading everything first has to keep its results and its speed.

## Decision

[`StateSource`](../../core/bevm/state_source.blood) is a Blood service with four questions: an account with its code, a slot, whether an account has any storage, and the hash of an ancestor. `tx_apply_on_demand` and `system_call_on_demand` need one in scope. The caller writes a layer and wraps the call in `provide`, as for [`NativeBackend`](0007-native-backend-package.md).

The `State` is made with `State.new(false)`. It works as a cache in front of the source: a value that it lists is never asked for, and every answer is loaded into it. Loading isn't journaled, so no revert takes an answer back, and the next transaction finds it. The engine asks only where a read has already missed.

| | Service in scope (chosen) | Run again after a miss | Resume the instruction that missed | A source stored in `State` |
|---|---|---|---|---|
| **Cost of loading first** | None in the source path, because the question sits behind a miss | None | A copy of the frame before each instruction, or a way to undo half of one | A check for each miss |
| **Cost on demand** | One question for each value | The work grows with the square of the number of values, and an attacker chooses that number | One question for each value | One question for each value |
| **Public API** | One service and two functions | A new outcome that names the value | A paused transaction that the caller holds | A new field, and every read of `State` has to be able to change it |
| **Existing callers** | Compile unchanged | Compile unchanged | Compile unchanged | Those that read a `State` without `mut` don't compile |
| **Checkpoints** | Answers are outside the journal, so a revert keeps them | Nothing to get wrong, because each run starts again | Pops, gas, memory and warm entries of the instruction must all be undone | As for the service |

Running again is what [ADR 0003](0003-precompiles-by-restart.md) does for precompiles, and it suits tests only. Blood can't store a closure in a struct, which rules out the last design in any case.

## What a source has to know

- **Every answer describes the state before the first transaction that ran on that `State`.** The engine keeps later changes itself. So the slots of an account that didn't exist are zero, also if a transaction has created it since.
- **`.None` is an account known to be absent. `Missing` is a source that failed.** A failure is `TxUnsupported`, and never an EVM result ([ADR 0004](0004-unsupported-is-not-a-result.md)). Accounts, storage, logs, `Env` and the warm sets are as before, and what was loaded stays. `TxUnsupported` doesn't say that the source was the cause, so a source that can fail should remember that it did. The transaction can then run again on the same `State`, and asks only for the rest.
- **The code comes with the account.** Asking for it separately would need a code hash and a "not loaded" mark in the public `Account`, which every reader of code would have to handle. The cost is that `BALANCE` of a contract loads its code.
- **`has_storage` is a separate question**, because EIP-7610 forbids a creation at an address with storage and no list of slots can prove that there is none. It is asked only if the account exists and has neither nonce nor code. The specification's own code checks only the nonce and the code, a gap that [ADR 0010](0010-two-kinds-of-gas.md) records.

## When it asks

- **Once for each value**, also if the frame that asked reverts. A state made with `State.new(true)` asks for nothing, because everything that it doesn't list is absent.
- **The sender last.** The checks that need only the transaction and the block come first, so a transaction that they refuse asks for nothing. The target is asked for when it runs, not when the transaction is validated.
- **Never before the gas is paid.** Each access is charged first on both forks. On Amsterdam, a transaction whose gas ends in its delegations doesn't ask for its target. A block access list depends on that.
- **Not for what the engine can know.** The storage of an account created in the same transaction is zero. So is that of an account known to be absent, and of one that a transaction deleted.
- **For a block hash, only if `Env.hashes` doesn't list it.**
- **At the end, for the block's beneficiary**, and on Osaka for the beneficiary of a `SELFDESTRUCT` that had nothing to send. On Amsterdam the opcode asks for it, since [ADR 0016](0016-block-access-record.md).

## Consequences

- Blood compiles the code that needs a source once for each source, so a caller without one pays no indirect call. Splitting the engine this way did change what the compiler inlines. The benchmark workloads took up to 7% more instructions until ten small functions got `@inline(always)` and a new frame took its caller's place directly, without three copies. Now each takes no more than before. See the comment at [`State.account`](../../core/bevm/state.blood).
- `tx_validate`, `execute_calls`, `execute_in` and `Frame.step_in` have no form with a source. They still report `Missing`.
- `State` doesn't record which values a transaction read. A block access list also needs reads of values that were already loaded, so it has [its own record](0016-block-access-record.md).
- The review of #110 changed `bevm-signed` to take all state from a source and ran the 14,664 Osaka and 16,907 Amsterdam cases. Every reply was the same as with the state loaded first, also when the source failed at each request in turn and the transaction ran again. That program isn't in the repository, and CI doesn't repeat the run.
- Before Cancun, `SELFDESTRUCT` deletes a contract whose storage the source still has. Before Paris, EIP-161 does the same to an empty account, which can have storage from a creation before that EIP. `State` remembers those addresses, because an account that exists there again would otherwise have its old slots. `State.is_wiped` tells the host, which can't see slots in `storage` that nobody read. The reviews of #112 found both, and [its report](../../evidence/older-forks-parity/report.md#state-from-a-source) has a run that checks it.
- A source answers inside the transaction, so a slow one holds it up. It can't ask for several values at once.
