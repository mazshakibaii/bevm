# Frame host API

For callers that supply their own state and run code directly in Blood. To run a whole block, use [`run_block`](https://bevm.aorta.network/blocks). To run a whole transaction, use `tx_apply` or the [transaction adapter](../adapters/state/blood.md) instead. `tx_apply_on_demand` does the same and asks a `StateSource` in scope for each account and slot that the `State` doesn't list ([ADR 0013](adr/0013-state-on-demand.md)). `tx_apply_observed` also shows the run to an `Observer` ([ADR 0015](adr/0015-observe-transactions.md)). The functions below have neither form. This page covers `execute_in`, which runs one frame, then `execute_calls`, which also runs nested calls and creations.

```text
let s = State.new(false)                  // false: unlisted data is Missing. true: it is absent or zero
s.load_account(address, .Some(account))   // prestate, not journaled. .None means known absent
s.load_slot(key, value)                   // sets original and current
let _ = s.warm_account(address)           // the caller warms sender, target, coinbase, precompiles, access list
let mark = s.checkpoint()
let done = execute_in(Frame.new(gas), .Osaka, code, ctx, env, mut s)
s.release(mark)?                          // commit. Or s.rollback(mark)? to undo a frame that succeeded
s.end_transaction()                       // read s.logs, s.refund and s.touched first
```

- **Addresses** are `Word`s with the top 96 bits zero: `Word { a: 0, b: w.b & 0xffffffff, c: w.c, d: w.d }`. Opcode operands are masked. `State`, `CallContext` and `Env` do not mask or check, so the caller must.
- **Rollback.** `execute_in` keeps changes on STOP and RETURN only. Every other halt, including `Unsupported`, undoes the frame's accounts, storage, transient storage, logs, refund, warm entries and touches. `Frame.step_in` never rolls back: a caller that steps must take its own checkpoint.
- **Touched accounts (EIP-161).** A nested CALL or STATICCALL that starts adds its recipient to `State.touched`, inside the callee's checkpoint, so a revert takes it back. CALLCODE and DELEGATECALL do not. `end_transaction` only clears the set and deletes no account. `tx_transition` first deletes the sender, target, beneficiary and touched accounts that are empty, so the post-state used for the root omits them. A caller of `execute_in` must do this itself before `end_transaction` and before computing a root.
- **Checkpoints close once, newest first.** `release` keeps the changes, and an enclosing checkpoint can still undo them. `rollback` undoes them. A closed checkpoint, or one with a newer checkpoint still open, fails with `StaleCheckpoint` and changes nothing. `end_transaction` closes all of them. Do not use a checkpoint on another `State`: that is not detected.
- **Unsupported is not a revert.** It means missing data or a missing opcode. Stop the whole transaction and report it. Do not push 0 for a child call that ends this way.
- **The fork** is the argument, not `Env.fork`, which only a transaction reads. See [ADR 0009](adr/0009-fork-in-the-environment.md). On `.Amsterdam`, state is paid from ordinary gas unless you set `f.state_gas = StateGas.of(amount)`. A destroyed account there keeps its balance: set its nonce to 0 and its code to empty instead of deleting it. See [ADR 0010](adr/0010-two-kinds-of-gas.md).
- **Refund** is signed and uncapped. The transaction engine applies the EIP-3529 cap.
- **Gas** in `done.gas_left` excludes the refund. Charge intrinsic gas before `Frame.new`.
- **`execute_in` does not do:** value transfer, nonces, EIP-7702 delegation, precompiles, CALL and CREATE. SELFDESTRUCT runs, but the caller must delete `State.destroyed` accounts, as `tx_transition` does after the fees and before the EIP-161 pass. With partial prestate, the slots of an account that you listed as absent are zero, and from v0.2.0 so are those of a contract that the current transaction creates. Any other unlisted slot is `Missing`, and it cannot be seen as a collision.

## Nested calls

`execute_calls` takes the same arguments as `execute_in` and also runs CALL, CALLCODE, DELEGATECALL, STATICCALL, CREATE and CREATE2. Use it for a transaction's top frame.

```text
let done = execute_calls(Frame.new(gas), .Osaka, code, ctx, env, mut s)
```

- **The caller still prepares the root.** Move its value, warm the usual addresses and charge intrinsic gas first. The engine moves the value of nested CALL, CREATE and CREATE2 only. `code` runs as given, so resolve an EIP-7702 delegation of the root first: warm the delegate at no charge and pass its code. `tx_transition` does this.
- **Each callee has a checkpoint.** STOP and RETURN keep its changes until an enclosing frame fails. Any other EVM halt undoes them, including its value transfer and its own warm entries. The target stays warm, because the caller paid for it.
- **Nested calls follow one EIP-7702 delegation.** The delegate has its own access charge, and its code runs in the target's context. A precompile runs only if it is the called address. Delegating to one gives empty code and never asks the backend.
- **Unsupported stops the whole run.** Every change is undone, and the outcome has no gas or output. This covers precompile targets without a [native backend](precompiles.md), and missing prestate (a delegate's included). A static CREATE, CREATE2 or SELFDESTRUCT is a `StaticViolation`.
- **Limits.** The root has depth 0 and frames run to depth 1024. Suspended frames may hold `CALL_HELD_LIMIT` (256 MiB, or 2 GiB before Osaka) of memory, call data, return data and twice their code. That is an engine limit and gives `Unsupported`. The running frame is not counted.
- `execute_in`, `execute` and the JSONL frame CLI still report the four call opcodes, CREATE and CREATE2 as `Unsupported`.
- **Creations.** The new account has nonce 1 inside its own checkpoint. The creator's raised nonce and the warm address outlive a failure. Deposited code costs 200 gas a byte, holds at most 24,576 bytes since Spurious Dragon and may not start with 0xef since London. The nonce is 0 before Spurious Dragon.
