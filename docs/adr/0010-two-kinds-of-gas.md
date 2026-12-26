# ADR 0010 · A frame carries two gas budgets

26 December 2026, for #91 and #92. It builds on [ADR 0009](0009-fork-in-the-environment.md) and is part of Amsterdam (#84).

## Context

EIP-8037 splits gas. State gas pays for data that stays: 183600 for an account, 97920 for a storage slot, 35190 for a delegation and 1530 for a byte of code. Ordinary gas, which the EIP calls execution gas, pays for the rest and stops at 2^24 for a transaction. A gas limit above that is a reservoir that only state can use. A state charge that the reservoir cannot cover takes the rest from ordinary gas, but nothing goes the other way.

The hard part is what comes back. A slot that is emptied again returns its state gas at once, to the budget that paid last. A frame that fails returns all of its state gas, even if it was ordinary gas before. The frame that gets a refund may not be the one that paid.

## Decision

- **State gas lives in the frame**, as `Frame.state_gas` in [state_gas.blood](../../core/bevm/state_gas.blood). `left` is what remains, `base` what the frame returns to if it fails, and `spilled` what it borrowed from ordinary gas. `Outcome` has the same field.
- **A callee gets all of `left`**, and none of it is held back as EIP-150 does with ordinary gas. The caller takes back what the callee returns.
- **`Frame.finish` settles a failure.** A revert returns the borrowed gas as ordinary gas. A halt burns it, and both return `base`. So a caller adds up every outcome in the same way.
- **A refund repays `spilled` first**, also when a callee's refund reaches the caller that had borrowed. At most one of `left` and `spilled` is ever above zero.
- **The caller pays for a callee's new account** and gets it back if the callee fails or never starts. `ActiveCall.refundable` remembers that.
- **What a transaction pays before its first instruction has its own checkpoint** in [tx_transition.blood](../../core/bevm/tx_transition.blood): delegations, the account of the target, and access to a delegate. Running out there undoes the delegations. A frame that fails later keeps them and their price.
- **`Receipt` reports three sums.** `gas_used` is what the sender pays. `execution_gas` and `state_gas` are what the transaction adds to each budget of its block, before refunds (EIP-7778).
- **Prices are chosen where they are charged**, by the frame's `fork`, as ADR 0009 decided. The refund counter for ordinary gas is still the one in `State`.

ETH transfers write their log (EIP-7708) in the function that moves the ETH, inside the callee's checkpoint, so a failure takes both back.

## Consequences

- **Osaka pays nothing for each instruction.** Its frames have a `state_gas` of zero, which only calls, creations and the end of a frame touch. The fast path in [run.blood](../../core/bevm/run.blood) has not changed, because no opcode in it has a new price. SLOAD costs the same in both forks.
- `execute_in`, `execute_calls` and `execute_owned` keep their signatures. A caller that runs a frame on Amsterdam sets `f.state_gas = StateGas.of(amount)`. Without that, all state is paid from ordinary gas.
- `Frame` has a new field without a default, so a caller that writes out a whole `Frame` has to add it. `Frame.new` and `Frame.with_buffers` start with zero.
- `Frame.gas` alone no longer says whether an Amsterdam frame can pay for a slot. The GAS opcode still returns only that, as the EIP requires.
- EIP-7610 lets an empty account with storage block a creation. The creator then pays for the account and gets it back. The executable specification does not have this case, so only the EIP's text and a unit test support it.
