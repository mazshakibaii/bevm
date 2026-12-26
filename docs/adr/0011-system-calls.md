# ADR 0011 · System calls follow EELS, and a target without code is its own result

26 December 2026, for #99.

## Context

A block starts and ends with calls that no transaction pays for. The EIPs describe them in a few lines each, and EELS has one function for them, `process_unchecked_system_transaction`, with a checked version around it. REVM has `system_call`. They differ in details that the four Osaka contracts never show, but that another contract could.

What a call without code means depends on the contract. EIP-2935 and EIP-4788 say that it fails silently. EIP-7002 and EIP-7251 say that the block is invalid. In EELS the unchecked version then returns a success with no output, which a host can take for a call that ran.

## Decision

- **`SystemCall` is `NoCode` or `Ran`.** The host has to match on it, and decides what `NoCode` and a failed `Ran` mean for the block. BEVM doesn't know which contract it calls.
- **Where EELS and REVM differ, EELS on Osaka is right.** The REVM column comes from reading its code, not from a run.

| | EELS and BEVM | REVM at the pinned commit |
|---|---|---|
| Gas on Osaka | 30,000,000 | 31,566,720 on every fork, because it adds Amsterdam's reserve for state |
| GASPRICE | The block's base fee | 0 |
| Warm at the start on Osaka | Only the delegate, if the target has an EIP-7702 delegation | The target too |

- **Nothing happens at the end but the end.** EELS deletes no destroyed account after a system call, so an account that the call creates and destroys stays, with nonce 1. Warm entries, transient storage, logs and the refund are cleared, and the current values of slots become the original ones for the next transaction.
- **`Env` is the same afterwards,** also after a success. `tx_apply` leaves its sender and gas price there, but the system address is no use to a host.
- **A precompile as the target is `TxUnsupported`.** No block needs one. EELS would run it, and call it a target without code in the checked version.

## Consequences

- A host gets `Receipt` for a call that ran, as for a transaction. Its `gas_used` has no refund taken off and does not count towards the block, and its logs do not belong in any receipt of the block.
- A system contract that calls a precompile with more than 16,777,216 gas is unsupported, because a native request has the limit of a transaction. None of the four contracts calls one.
- **On Amsterdam EELS prepares a system call like a transaction.** The target, the system address, the beneficiary and the precompiles start warm, and a delegate costs 3000, or 100 if it is warm already. The call also has 1,566,720 of [state gas](0010-two-kinds-of-gas.md), enough for 16 new slots. `gas_used` is both kinds together.
