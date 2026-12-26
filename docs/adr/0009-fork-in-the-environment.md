# ADR 0009 · The block environment names the fork

25 December 2026, for #89. The first step towards Amsterdam (#84).

## Context

Every rule for a transaction was Osaka's. Frames already took a `Fork` as an argument, because `Prague` had a few rules, but `tx_apply` and the functions around it had no way to choose. Amsterdam changes prices in nearly every part of a transaction, and needs one more fact about the block, its slot number.

## Decision

- **`Env.fork` chooses the rules of a transaction.** The fork follows from the block, and every transaction function already takes the block's `Env`. It defaults to `Osaka`, and `Env.slot_number` to zero, so an `Env` written for v0.1.0 still compiles and gives the same results.
- **A frame keeps its `fork` argument.** `Frame.step` has no `Env`. The transaction functions pass `env.fork` on. A caller that runs a frame directly passes the fork itself, and `Env.fork` is ignored there.
- **One engine holds every fork.** A rule asks for the fork where it differs. There is no second interpreter, and no table of prices for each fork.
- **What is not built is refused.** Until #93, a transaction on any fork but Osaka is `TxUnsupported`, and a frame on Amsterdam halts as `Unsupported` at each opcode whose new price is missing. [ADR 0004](0004-unsupported-is-not-a-result.md) explains why.

## Consequences

- **The fast path in [run.blood](../../core/bevm/run.blood) takes no fork.** Every opcode it repeats means the same and costs the same in all three forks. An opcode that changes has to leave the fast path or bring the fork in. [run_tests.blood](../../core/bevm/run_tests.blood) compares it with `Frame.step` on each fork.
- A caller that runs frames can name one fork in the argument and another in `Env`. The argument wins, and nothing reports the difference.
- `Fork` is a public enum, so a caller that matches on every variant without `_` has to add each new fork.
- The chain ID still doesn't choose a fork. The host knows which fork its block has.
