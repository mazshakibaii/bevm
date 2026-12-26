# ADR 0014 · Forks before Osaka

26 December 2026, for #104, #105 and #106. It continues [ADR 0009](0009-fork-in-the-environment.md) and is part of #102.

## Context

Thirteen forks come before Osaka, from Frontier to Prague. They differ from it in which opcodes exist, in what most of them cost, in when an account exists, in the precompiles and in which transactions are valid. Osaka is the fork that a node runs all day, so it must not pay for any of this.

The rules were read from the execution specification, one step at a time. Most differences are a price or a missing opcode. These are not:

- **Before Spurious Dragon an empty account can exist.** A call creates its target even without value, a new account costs 25000 gas because it doesn't exist and not because it is empty, and nothing removes empty accounts.
- **Before Tangerine Whistle a call passes exactly the gas that its operand names**, and runs out if it has less.
- **In Frontier a creation that can't pay for its code still succeeds**, without code.
- **Before Cancun SELFDESTRUCT always deletes the account**, and before London it gives a refund, once for each account.
- **From Spurious Dragon to London a touch of the empty account 3 outlives the failure of the frame that made it.** Mainnet once needed this rule, and it is part of the specification.

## Decision

- **`Fork` names all 15 forks in order**, so a rule can ask whether a fork is before another. Petersburg stands for Constantinople too, because mainnet took both in one block. The glaciers and the DAO fork have no rules of their own for a transaction.
- **Osaka comes first where a price differs.** A test for Amsterdam becomes a test for Osaka, and the other forks share the slow side of it. So Osaka does no more comparisons than before. [older.blood](../../core/bevm/older.blood) and [tx_older.blood](../../core/bevm/tx_older.blood) hold the rules of older forks, and [native_prices.blood](../../core/bevm/native_prices.blood) their precompile prices.
- **One table says when each opcode arrived.** `Frame.step` and the frame loop read it before anything else on the forks that need it.
- **The fast path runs from Cancun on.** Every opcode in [run.blood](../../core/bevm/run.blood) means and costs the same in Cancun, Prague, Osaka and Amsterdam. Earlier forks run each instruction through `Frame.step`, in the loop that also serves an observer. The loop is chosen once for each frame.
- **The engine prices the precompiles 0x01 to 0x08.** The price of MODEXP and of the BN254 curve depends on the fork. The first four never changed, but calls that differ only in their gas are then one request, and an old test makes 50000 of those. The engine asks the backend for the result with all the gas there is, 2^64 - 1. With that much gas a backend must not apply Osaka's limit of 1024 bytes to MODEXP. No other call can have that much. The `NativeBackend` service keeps its signature, and a backend written for v0.1.1 still answers everything except a longer MODEXP, which is then `Unsupported`.
- **A caller that supplies answers one at a time is never asked for SHA-256 before Osaka.** Each new answer runs the transaction again, and an old test hashes its own hash more than 10000 times. The standard library has SHA-256, so the engine computes it. A backend in the same process still gets the call.
- **Suspended frames may hold 2 GiB before Osaka**, not 256 MiB, because nothing limits the gas of a transaction there. One test of the specification has 1024 frames with 1 MB of memory and 1 MB of call data each.
- **Validation of a transaction has one function for every fork before Osaka**, in the order of the specification.
- **The decoder takes the fork's rules as a value**: the newest type, whether `s` can be high and whether `v` can name a chain. `decode`, `decode_on` and `signed_tx` keep the newest rules, and `decode_with` and `signed_tx_on` take others.
- **`Env.prevrandao` holds the difficulty before Paris**, because opcode 0x44 returns one or the other. The other new block fields are zero where a fork doesn't have them.

## Consequences

- A frame before Cancun runs slower, because it has no fast path. A second copy of the loop could fix that, once somebody needs those forks to be fast.
- `Fork` has 12 new variants. A caller that matches on every variant without `_` has to add them.
- A touch of account 3 is remembered however many callers fail around it, as on mainnet. The specification forgets it if a call to it succeeds and its caller then fails.
- A fork before Berlin has no warm addresses. The sets in `State` may still fill up, but no price reads them.
- EIP-7610 lets storage block a creation on every fork, as the EIP says. The specification destroys that storage instead, also in Osaka. No case of the corpora depends on it. Mainnet has a few such accounts, and nobody can create a contract at one without a hash collision.
- The hash of a block that the caller doesn't supply is still `Unsupported`, also for block 0.
