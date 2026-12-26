# ADR 0012 · A transaction carries the checks it skips

26 December 2026, for #100.

## Context

Tools that estimate gas or preview a call run transactions that Ethereum would refuse: from an account with no ETH, with the wrong nonce, or with no fee. BEVM applied every check to every transaction. REVM has a switch for each check in `CfgEnv`. Geth's `eth_call` always skips the nonce, the sender's code and the limit for one transaction, and skips the base fee when the fee is zero.

## Decision

`Tx.skip` is a [`TxSkip`](../../core/bevm/tx.blood) with five switches, all off by default. A `Tx` written for v0.1.1 compiles and gives the same results.

It belongs to the transaction and not to `Env`, because one `Env` serves a whole block. A simulated call can't leave a check off for the transactions after it. Every function that takes a `Tx` has the switches, and no function needed a new form. Decoding never sets them, so the programs apply every check.

| Switch | Without the check |
|---|---|
| `nonce` | `Tx.nonce` is ignored. The account's nonce goes up by one, and a creation gets the address of the account's nonce, not the transaction's. An account whose nonce is 2^64 - 1 is still refused, as `NONCE_IS_MAX` |
| `balance` | A sender who can't pay gets exactly the ETH that is missing. See below |
| `base_fee` | A maximum fee below the base fee becomes the gas price, and `GASPRICE` returns it. The beneficiary gets no tip, and the whole fee is burnt. `BASEFEE` still returns the block's. A higher maximum is priced as always |
| `block_gas_limit` | The gas limit may be above the block's. `GASLIMIT` still returns the block's. The limits for one transaction stay: 2^24 on Osaka, and 2^32 - 1 on Amsterdam |
| `sender_code` | A contract can send. It keeps its code, and calls to it run that code |

**Skipping the balance check creates ETH.** The amount is `gas limit × gas price + blob fee + value - balance`, at the prices that the transaction really pays, or zero if the balance covers that. The sender gets it before paying, and from there every rule is the usual one:

- The code sees a sender with a balance of 0, unless the sender could pay without help.
- The value reaches the target, the tip reaches the beneficiary, and unused gas goes back to the sender. After a failed call the value goes back too. Nothing takes the added ETH away afterwards, so a sender who had none can end with some.
- `TxPlan.shortfall` is the amount. A caller who needs it runs `tx_validate` and then `tx_transition`, or validates before `tx_apply`. The sender's real change is its balance afterwards, less `shortfall`, less its balance before.

To add no ETH for gas, set both fees to zero and skip the base fee check. Then only a missing value is added.

**What no switch changes:**

- Missing data is still `TxUnsupported`. The sender's account is read even when all its checks are skipped ([ADR 0004](0004-unsupported-is-not-a-result.md)).
- No sum wraps. A cost over 256 bits is refused as `INSUFFICIENT_ACCOUNT_FUNDS`, because no balance covers it. If the value would take the target over 256 bits, the transaction is `TxUnsupported` and changes nothing.
- The intrinsic gas, the priority fee, the blob fee and count, and the rules for each type. For a blob transaction with no blob fee, set `Env.blob_base_fee` to zero.

## Compared with REVM and Geth

Read from the source of REVM at `6b2e655b` and Geth v1.16.7, not run against them.

- **Balance:** the same balances as REVM, which raises the balance to the value after a subtraction that stops at zero. REVM doesn't report the amount. Geth has no such switch: a sender who can't pay the fee and the value is refused.
- **Base fee:** the same prices as REVM. Geth skips this check only for a fee of zero, and then `BASEFEE` returns 0.
- **Nonce:** both use the account's nonce, as here. REVM still refuses a transaction nonce of 2^64 - 1, which is ignored here.

## Consequences

- A receipt from a transaction with a switch on is not an Ethereum result. The receipt doesn't say so. The caller set the switch and has to remember it.
- With all checks on, a transaction costs 12 more instructions, of about 5,200 for a transfer. The balance that a simulation needs is worked out in its own function, because inside `txv_sender` it cost every transaction 30 more.
- REVM can also skip the whole fee, the priority fee check and the limit for one transaction. Nobody has asked for those here.
