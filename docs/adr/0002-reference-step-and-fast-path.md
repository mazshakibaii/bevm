# ADR 0002 · One reference step, and a fast path that refuses

In the engine since #47. Written down on 24 December 2026 for #55, after the independent review in #52. It describes a decision the code already made and approves no gate.

## Context

`Frame.step` executes one instruction and is easy to check against REVM after every step. Running it for each opcode was slow, because the stack top, gas and program counter went through memory. A second interpreter would be faster, but every halt and every rare rule would then exist twice.

## Decision

`Frame.step` stays the only definition of an instruction. [run.blood](../../core/bevm/run.blood) repeats common opcodes for the case in which they succeed. A handler there changes nothing until it knows that the whole instruction succeeds. Otherwise it refuses, and `Frame.step` executes that instruction from the same state. So each halt, fault, host opcode and rare opcode has one implementation, and the arithmetic functions are shared.

`--trace` runs `Frame.step` alone. The plain command, `execute`, `execute_in` and `execute_calls` use the fast path.

## Consequences

- **An opcode on the fast path has two gas costs and two stack effects.** Change both. A trace cannot show a difference.
- **Checks.** [run_tests.blood](../../core/bevm/run_tests.blood) compares the two at every gas amount, and [run_depth_tests.blood](../../core/bevm/run_depth_tests.blood) at the depth that each DUP and SWAP reaches. [compare.py](../../adapters/compare.py) requires each engine's plain result to equal the end of its own trace, on 4,000 generated frames and the kit's 235. The Osaka replay runs the fast path from end to end.
- A bug in a shared function is in both paths. Only REVM, the fixtures and the Python or literal values in the tests can show it.
- One generated opcode table would remove the repetition. It is a possible later change, not a decision.
