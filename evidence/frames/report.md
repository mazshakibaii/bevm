# #19 · Can the Blood frame run every opcode that needs no host, exactly as REVM does?

24 December 2026 · issue #19 · V01–V11 and V14 · base 84b92b4 · code 716681a58bb554789399f6a1123b466dad63e607 · lanes: arithmetic 57fdca4, flow 6d5b765, memory ecb5afc

**Yes, on everything tested here.** Both engines pass **235/235** frozen smoke frames and agree at every step. S03 had BEVM at 156/235. This is not Ethereum parity: opcodes that need a host are unsupported and the official fixtures were not run.

## Results

| Check | Expected | Observed |
|---|---|---|
| Kit smoke, BEVM and REVM | 235/235 each, exit 0 | 235/235 each, exit 0 |
| Smoke inputs compared step by step | 235 agree | 235 agree |
| S03 traces, regenerated | equal to [traces.jsonl](../S03/traces.jsonl) | byte-identical |
| Blood tests, VM and native | 27/27 each | 27/27 each |
| `blood check`, `blood lint` | clean | clean, 0 findings |
| Repository tests with frame and S05 batch engines | 134, private checks skip | 131 passed, 3 skipped |
| `verify.sh` without engines | pass | 106 passed, 28 skipped, kit 10/10, 10,000 toy traces |
| S05 batch adapter rebuilt on this engine | contract tests pass | 28/28 native Blood tests, Python contract tests pass |
| Random frames, seeds 1 to 3, every step | no divergence | 60,000 frames, 0 divergences |

Of the 60,000 random frames, 59,040 ran to a result in both engines. The other 960 stopped at the same unsupported host opcode in both. About a third of seed 1 ended in a stack underflow, so the random run is broad but not deep. [test_vm_random.py](../../tests/test_vm_random.py) keeps 4,000 such frames.

Expected values are literals or Python integers in [arithmetic](../../tests/test_vm_arithmetic.py), [flow](../../tests/test_vm_flow.py) and [memory](../../tests/test_vm_memory.py). They cover exact gas and one less, high limbs, shifts of 256 and more, 512-bit MULMOD, truncated PUSH, untaken jumps to bad targets, overlapping MCOPY and unpayable memory. Only the random run uses REVM as its oracle.

## Red and green

- **Merge.** Two tests failed because they expected ADD and the other new opcodes to be unsupported. `smoke.py` rejected 235/235 because it pinned 156. All three are updated. The list of gaps is gone, and any unsupported smoke frame now fails.
- **Gate.** Canned engines prove that `smoke.py` still rejects an unsupported frame from one or both engines, a wrong status, gas or output, a wrong value shared by both engines, a missing row, a crash and a wrong step before a right result.
- **Slow jumps.** The flow lane rescanned the code on each jump. A 24,576-byte loop with 3 million gas exceeded a 5 s limit. A map of instruction starts, built once per frame, now passes it.
- **A test that tested nothing.** The lane's largest-code jump case had an odd filler length, so its JUMPDEST was PUSH data. It expected a failure and got one for the wrong reason. The case now has a valid and an invalid target.
- **Halt causes.** Bad jumps and reads past the return data have their own names, `InvalidJump` and `ReturnDataOutOfBounds`, in place of borrowed ones.

| Deliberate fault | S03 frames that diverge | Smoke frames that diverge |
|---|---:|---:|
| PUSH0 costs 3 instead of 2 | 8/8 | 86/235 |
| CLZ live before Osaka | 1/8 | 0/235 |
| MSTORE swaps its low limbs | 3/8 | 74/235 |
| Jump accepts PUSH data | 0/8 | 1/235 |

Each fault also fails the repository tests.

## Limitations

- **Host opcodes** stay unsupported in both engines: 0x30–0x34, 0x3a–0x3c, 0x3f–0x4a, SLOAD, SSTORE, TLOAD, TSTORE, LOG, CREATE, CALL and SELFDESTRUCT families. A test pins this exact set.
- **Call data and return data** cannot be supplied through the JSONL protocol. Nonempty buffers have Blood tests with literals and no REVM comparison.
- **Memory above 64 MiB** is reported as unsupported after it is paid for, which needs more than 8.5 billion gas. REVM has no such limit here.
- **REVM adapter crash.** CODECOPY of 2^64 − 1 bytes with 2^64 − 1 gas kills it with SIGSEGV, exit 139. BEVM returns an exception. The test skips that row for REVM only, so it has no independent comparison.
- **KECCAK256** uses `std.crypto.keccak256` from Blood 0.0.21, which is unaudited.
- **Not run:** `replay.sh` and `mutants.sh` themselves, because they download toolchains and crates. Their steps ran by hand with the pinned local compiler and a prebuilt REVM. The final scripts passed no clean replay. The two private S05 checks and the DvP replay skipped.
- Performance was not measured. x86-64 only.

## Environment and replay

Linux x86-64, Blood 0.0.21, Clang 18, libLLVM 20.1, offline with verdict caching off. REVM at the pinned commit 6b2e655b. Neither engine sees an expected value. SHA-256 of the binaries used: `bevm-frame` 00e9ca0dd7e53e635dd2af551835a936b040b46f90826ff11a46fdfd1004e302, `revm-frame` 6c51085c9c1910122035ceb38e19bd07aaf7b6802dfe6afaf23dbd711468bbe3.

```bash
bash adapters/replay.sh /tmp/frames
bash adapters/mutants.sh /tmp/frames/revm-frame /tmp/frames-mutants
export BEVM_FRAME=/tmp/frames/bevm-frame REVM_FRAME=/tmp/frames/revm-frame
python3 -B -m unittest discover -s tests
bash experiments/bench/build.sh /tmp/frames-bench
bash tools/ci/verify.sh
```

## Remaining

The host runs CI, a clean replay and separate reviews. A host interface, call data in the frame protocol and the official state fixtures are the next gaps. No approval is recorded or implied: scope, security and release decisions stay pending with their owners.
