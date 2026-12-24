# Scope and disposition faults: Blood against scoped Rust (#45)

**No difference in compiler detection on this challenge.** Blood and Rust each rejected the same 4 of 7 mutants, and each compiled the same 3 into the same wrong states. This gives no reason to change the [#17 recommendation](../blood-case/report.md).

## Challenge

A transaction bumps the nonce and pays a fee of 10, then a call frame moves a value of 30. It starts at nonce 7, balance 100. STOP keeps the frame. REVERT and OutOfGas undo only the frame, as in [tx_transition.blood](../../core/bevm/tx_transition.blood). The expected result, `stop=8,60 revert=8,90 oog=8,90` (nonce, balance), was worked by hand. Native output is compared with it, never one language with the other.

| Case | Defect | Blood | Rust |
|---|---|---|---|
| A1 | Nonce bumped through the frame | Compiler, `type_mismatch` | Compiler, E0599 |
| A2 | Transaction used while its frame is open | Compiler, `use_after_move` | Compiler, E0500 and E0501 |
| A3 | Value moved outside the frame | **Compiles**, revert and oog give 8,60 | **Compiles**, same state. Default lint objects |
| B1 | No arm for OutOfGas | Compiler, `non_exhaustive_match` | Compiler, E0004 |
| B2 | REVERT retains | **Compiles**, revert gives 8,60 | **Compiles**, same state |
| B3 | Wildcard arm retains OutOfGas | **Compiles**, oog gives 8,60 | **Compiles**, same state. Opt-in lint objects |
| B4 | Early return leaves the frame open | Compiler, `linear_not_consumed` | Compiler, E0069 |

- **Valid programs:** 3 of 3 per language build, pass lint and give the right state: one twin shared by all mutants, and one harmless variant per family. False positives: 0.
- **Controls:** an unrelated syntax error is not credited as a detection, and a wrong state is refused under a valid name, in both languages.
- **Lint is not a scored difference.** On A3 Rust reports an unused `mut` and an unused method, side effects of this tiny program and not the scope error. On B3 only clippy's opt-in `match_wildcard_for_single_variants` objects, and only because one variant is left. `blood lint` was clean on all three.

## Reading it with S04 and #17

- The Rust host uses #17's scoped, branded closure. B4 adds the early return that #17 left untested. A lone `Drop` guard would have accepted B4 and rolled back safely.
- Types separate the scopes. They do not say which effect belongs in which scope, or which halt retains. The independent state oracle stays necessary in both.
- Effects and dependencies were not tested. #17's undeclared clocks in Blood, and S04's `unsafe` dependency escape in Rust, still stand.

## Method and changes

Cases, expected states, wrong states and accepted diagnostics were committed at `64bd0f2`, before either program existed. The first check failed because the sources were missing. The first full run then had 11 mismatches: all 10 Blood cases, and Rust A2.

- **Harness faults:** the Blood package lacked the `Stdio` capability and the parser expected another diagnostic format.
- **Rust A2:** rejected as predicted, but with E0500 and E0501 instead of the declared E0499. Both were added after seeing the result.
- **Lint:** the single-variant lint was added after `wildcard_enum_match_arm` stayed silent on B3.

No defect, expected state, wrong state or predicted stage changed.

## Reproduce

```sh
taskset -c 0-6 python3 -B experiments/comparison/safety/check.py NEW_DIR   # exit 0, mismatches=0
```

Needs Blood 0.0.21 (`ecd70744`), Clang 18.1.3 through `BLOOD_CC=clang-18`, and Rust and clippy 1.97.1 on PATH. Release builds, overflow checks on. x86-64 Ubuntu, Linux 7.0.0-44. Logs stay in NEW_DIR.

## Limits

- Seven small mutants in two families, one fixed input, three halts, one machine. No nested frames, panics, traps, host faults, storage, logs or production EVM code.
- One AI worker wrote both sides and chose the mutants, knowing S04 and #17. No experienced reviewer checked either design.
- This is not a detection rate, a security claim or evidence about productivity. Equal results here do not show the languages are equal elsewhere.

## Repository checks

`tools/ci/verify.sh` did not finish within 2 minutes on the shared, loaded machine, so its 30 parts were run separately. Five test files passed only after unsetting `BEVM_FRAME`, which named a binary not built here. Their engine tests were skipped. **`test_answer_limit_is_the_engine_limit` in `test_precompile_bridge.py` failed, and a lone retry exceeded 50 s.** The cause was not diagnosed. This change touches no file it uses. The host should rerun `verify.sh` on a quiet machine.

**Effort.** About 10 minutes of worker time for both languages together, not split. Gates stay with their owners.
