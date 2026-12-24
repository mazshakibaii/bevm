# #26 · Can Blood run nested calls and undo exactly the frames that fail?

24 December 2026 · issue #26 (J07–J09) · base dd70ca4 (#22 merged, plus the shared request type) · lanes: gas fbbcba9, calls c78d3bc, examples 0f04b37 · tested code: 394d98d

**Yes, for synthetic frames checked against hand-derived values.** REVM did not run any nested call here, so this has no independent engine comparison. It is not transaction execution or Ethereum parity.

## Results

| Check | Expected | Observed |
|---|---|---|
| Blood tests: VM, native, native release | 185/185 each | 185/185 each, 0 refused |
| Native harness `hosted.cli.main` | 26/26 literal lines (9 from #22, 17 new) | 26/26 |
| Deliberate faults, `mutants.sh` | 11 caught, control passes | 12/12 as expected |
| Kit smoke, BEVM and REVM, no host | 235/235 each | 235/235 each, all steps agree |
| Random frames without a host, seeds 1 and 2 | no divergence in 10,000 | 9,847 agree, 153 unsupported by both |
| `blood check`, `blood lint` | clean | clean |
| `verify.sh` with both frame engines and the harness | pass | 174 run, 0 failed, 19 skipped, kit 10/10 |

The skips need the S05 batch engines, private S05 pairs, the DvP runner, or the trie and transaction binaries. The REVM rows show no change in hostless frames. They say nothing about calls.

## What is supported

- CALL, CALLCODE, DELEGATECALL and STATICCALL through the new public `execute_calls`, in one loop without native recursion.
- 63/64 forwarding, 2,300 stipend, value and new-account prices, cold and warm targets, memory growth, output and return data.
- Depth 1024, and too little balance: flag 0 and the gas comes back.
- Static mode inherited through deeper calls.
- One #22 checkpoint per callee. Its semantics are unchanged.

| Issue criterion | Native lines, each also covered by Blood tests |
|---|---|
| Failing child restores balance, storage, transient, logs, refund and warmth | `call_revert`, `call_retry` |
| Enclosing revert after a successful child | `call_outer_revert`, `call_outer_after` |
| Warm and cold account | `call_retry`, `call_repeat` |
| Stipend, new account | `call_stipend`, `call_new_account` |
| Static inheritance | `call_static`, `call_static_deep` |
| Returned bytes | `call_output` |
| Balance and depth failures | `call_poor`, `call_depth` (1,025 frames) |
| Unsupported is not a revert | `call_unsupported` |

## Independent expectations

Gas is summed by hand from EIP-150, 2929, 3529, 1153 and 214. The sums are in the [harness test](../../tests/test_vm_hosted.py) and the [examples](../../core/bevm/calls_examples_tests.blood). All 17 new lines matched on their first run. The price order and call rules were also read against the Osaka EELS sources at 391d8a05. EELS was not executed. The lanes shared one plan, so a shared misreading could survive.

## Red and green

- **Lanes.** Each started red: the gas lane failed 11 tests on a stub, the examples lane 16 without calls. An early calls snapshot allowed depth 1025. That was fixed before the merge.
- **First merged run.** The VM passed 183/185 and refused two tests that need over 200 MiB, and lint exited 1 with `unwired_export` on `execute_calls`. CI would have failed on both.
- **Fix.** The limit is now a parameter of a private function. The two tests use 1 MiB on both engines. The real 256 MiB limit, one byte more, and a 200 MiB repeat run natively as `call_limit_at`, `call_limit_over` and `call_limit_again`. The harness is also the native caller that lint asked for. No gate changed.

## Limitations and remaining gaps

- **No differential run for calls.** The pinned REVM adapter disables them. This is the main gap.
- Precompiles, EIP-7702 delegated code, CREATE and SELFDESTRUCT stop the run as `Unsupported`. Static CREATE and SELFDESTRUCT do too, where Ethereum has a static violation.
- When a static value CALL also lacks gas, BEVM reports `StaticViolation` and EELS runs out of gas. Both consume all gas and fail the frame.
- The held limit is an engine limit. It excludes the running frame.
- Call data and code are copied for each call. Performance was not measured.
- Transaction wiring is left for #24. x86-64 only.

## Environment

Ubuntu 24.04.4, Linux 7.0.0-44, x86-64, Python 3.12.3. Blood 0.0.21 (#ecd70744), Clang 18.1.3, libLLVM 20.1.2, GNU ld 2.42. Native flags: `blood build --release`, `BLOOD_CPU` unset; tests in the default native profile and `--release`. Offline, verdict cache off. SHA-256: `bevm-frame` 5aa629348d28353d122ed6e5db3f4596683fc89a58848cdd1f2330e31b113c27, `revm-frame` 6c51085c9c1910122035ceb38e19bd07aaf7b6802dfe6afaf23dbd711468bbe3 (prebuilt), `bevm-hosted` d47a8c745dd7cc3ffe344d2df5d94e77fe277e56f6dd3eef57d46cb3d9ab4625. Logs are private: `evidence26.tgz`, SHA-256 83925930683b969164d29892a68afeb91573f6598a9f28245b71e57952c5dec9.

## Clean replay

Set up Blood as in [build.md](../../docs/build.md), with `BLOOD_CC=clang-18` and `BLOOD_LIBLLVM` pointing at libLLVM 20.1:

```bash
export BEVM_FRAME=/tmp/bevm-frame BEVM_HOSTED=/tmp/bevm-hosted REVM_FRAME=/path/to/revm-frame
blood check && blood lint
blood test --engine vm && blood test --engine native && blood test --engine native --release
blood build bevm.cli.main --release -o "$BEVM_FRAME" && blood build hosted.cli.main --release -o "$BEVM_HOSTED"
python3 -B tests/test_vm_hosted.py
python3 -B adapters/smoke.py "$BEVM_FRAME" "$REVM_FRAME" "$(mktemp -d)"
python3 -B tests/test_vm_random.py 5000 1 2
bash evidence/calls/mutants.sh /tmp/call-mutants
bash tools/ci/verify.sh
```

## Spend and approvals

Issue wall time: about 11 minutes from 02:24:20 UTC, of which integration took about 5. Worker effort is about 8 minutes in total, estimated from lane notes and commit times. Tokens and cost are unavailable. CI, host review, and scope, security and release approvals are pending with their owners.
