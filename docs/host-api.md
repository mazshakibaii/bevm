# Frame host API

For the transaction (#24) and call (#26) slices. It runs one frame of synthetic data. It is not a transaction engine.

```text
let s = State.new(false)                  // false: unlisted data is Missing. true: it is absent or zero
s.load_account(address, .Some(account))   // prestate, not journaled. .None means known absent
s.load_slot(key, value)                   // sets original and current
let _ = s.warm_account(address)           // the caller warms sender, target, coinbase, precompiles, access list
let mark = s.checkpoint()
let done = execute_in(Frame.new(gas), .Osaka, code, ctx, env, mut s)
s.release(mark)?                          // commit. Or s.rollback(mark)? to undo a frame that succeeded
s.end_transaction()                       // read s.logs and s.refund first
```

- **Addresses** are `Word`s with the top 96 bits zero: `Word { a: 0, b: w.b & 0xffffffff, c: w.c, d: w.d }`. Opcode operands are masked. `State`, `CallContext` and `Env` do not mask or check, so the caller must.
- **Rollback.** `execute_in` keeps changes on STOP and RETURN only. Every other halt, including `Unsupported`, undoes the frame's accounts, storage, transient storage, logs, refund and warm entries. `Frame.step_in` never rolls back: a caller that steps must take its own checkpoint.
- **Checkpoints close once, newest first.** `release` keeps the changes, and an enclosing checkpoint can still undo them. `rollback` undoes them. A closed checkpoint, or one with a newer checkpoint still open, fails with `StaleCheckpoint` and changes nothing. `end_transaction` closes all of them. Do not use a checkpoint on another `State`: that is not detected.
- **Unsupported is not a revert.** It means missing data or a missing opcode. Stop the whole transaction and report it. Do not push 0 for a child call that ends this way.
- **Refund** is signed and uncapped. The transaction engine applies the EIP-3529 cap.
- **Gas** in `done.gas_left` excludes the refund. Charge intrinsic gas before `Frame.new`.
- **Not done here:** value transfer, nonces, EIP-7702 delegation, precompiles, CALL, CREATE and SELFDESTRUCT. A CREATE must also decide what the storage of a new account is: with partial prestate its unlisted slots become `Missing` once the account exists.
