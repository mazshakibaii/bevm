# #22 · Can Blood frames use state, logs and an environment, and undo them exactly?

24 December 2026 · issue #22 · base aec313a (#19 merged) · types 2b9081d · lanes: state 318e2ac, ops 54b85dd, env 715239b, examples 4a009cf · merged 95359fb · tested code: 16bb3ea

**Yes, for single synthetic frames checked against hand-derived values.** REVM did not run any hosted frame, so this has no independent engine comparison. It is not transaction execution or Ethereum parity.

## Results

| Check | Expected | Observed |
|---|---|---|
| Blood tests: VM, native, native release | 92/92 each | 92/92 each |
| Native hosted harness, `hosted.cli.main` | 9/9 literal lines, two on Prague | 9/9 |
| Deliberate faults, `mutants.sh` | 13 caught, control passes | 14/14 as expected |
| Kit smoke, BEVM and REVM, no host | 235/235 each | 235/235 each, all steps agree |
| S03 traces | identical to the committed file | byte-identical |
| Random frames without a host, seeds 1 and 2 | no divergence in 10,000 | 9,847 agree, 153 unsupported by both |
| `blood check`, `blood lint` | clean | clean, 0 findings |
| `verify.sh` with both frame engines | pass | 135 run, 0 failed, 8 skipped, kit 10/10 |

The skips need the S05 batch engines, private S05 pairs, the DvP runner or `BEVM_HOSTED`. The hosted test is run separately.

## What is supported

- Prague and Osaka block, transaction and call context: 0x30, 0x32–0x34, 0x3a, 0x40–0x46, 0x48–0x4a.
- Accounts and code: BALANCE, SELFBALANCE, EXTCODESIZE, EXTCODECOPY, EXTCODEHASH.
- SLOAD, SSTORE, TLOAD, TSTORE and LOG0–4, with warm sets, original values, signed refunds and static rules.
- Nested checkpoints that close once, newest first, by `release` or `rollback`. A halt other than STOP or RETURN undoes the frame. An outer rollback undoes a successful one.
- Missing accounts, slots and block hashes halt as `Unsupported { op }`, never as zero or an EVM failure.

The JSONL frame CLI and hostless `execute` still report these opcodes as unsupported. The [host API guide](../../docs/host-api.md) is for #24 and #26.

## Independent expectations

Gas, words and logs are literals summed by hand from EIP-2200, 2929, 3529, 1153, 1052 and 214 in [host examples](../../core/bevm/host_examples_tests.blood) and the [native harness test](../../tests/test_vm_hosted.py). They include 22,105 gas for a cold 0 to 1 SSTORE and one less, the 2,300 sentry, and refunds of 4,800 and 19,900. The lanes shared one plan, so a shared misreading of an EIP could survive.

## Red and green

- **Address mask.** The first run of the merged lanes was 86/87. The plan and ops lane kept 96 address bits, not 160. The mask is fixed, and a test now covers all four opcodes that take an address with two addresses that differ only in the top byte.
- **Lint gate.** `blood lint` exited 1 with 18 `unwired_export` findings, which would have failed CI. The harness now calls the API natively. The gate is unchanged. `experiments/bench/build.sh` copies the harness as well, because it lints the same engine.
- **Stale checkpoints, found in review.** A checkpoint was a plain journal length. After an outer rollback and new writes, an old inner mark rewound live state. A test showed this on 95359fb. Checkpoints now have an identity that is never reused. A stale, repeated or out-of-order close fails with `StaleCheckpoint` and changes nothing, and `end_transaction` closes them all. Three of the faults attack this.
- **Wrong expectation.** One harness line expected 4,512 gas left and got 6,612. The previous successful SLOAD leaves the slot warm, so SSTORE costs 2,100 less under EIP-2929. The literal was corrected by that sum, not the engine.

## Limitations and remaining gaps

- No differential run for hosted opcodes. The pinned REVM adapter disables them. This is the main gap.
- No CALL, CREATE, SELFDESTRUCT, precompiles, value transfer, EIP-7702 delegation, refund cap or intrinsic gas.
- Checkpoint use is checked at run time, not by the compiler. One that is never closed blocks its parents until `end_transaction`, and one used on another `State` is not detected.
- `State` does not check that an address has its top 96 bits clear. Callers must.
- With partial prestate, creating an absent account makes its unlisted slots `Missing`. CREATE must settle this.
- `Map` hashing is unseeded, so chosen keys could collide. `set_account` stores a full copy of the code on each edit.
- KECCAK256 is Blood's unaudited `std.crypto`. x86-64 only. Performance was not measured.

## Environment

Ubuntu 24.04.4, Linux 7.0.0-44, x86-64. Blood 0.0.21 (#ecd70744), Clang 18.1.3, libLLVM 20.1.2, GNU ld 2.42. Native flags: `blood build --release` with default options and `BLOOD_CPU` unset; tests in the default native profile and `--release`. Verdict cache off, offline. REVM is prebuilt from the pinned commit 6b2e655b. SHA-256: `bevm-frame` 5aa629348d28353d122ed6e5db3f4596683fc89a58848cdd1f2330e31b113c27, `revm-frame` 6c51085c9c1910122035ceb38e19bd07aaf7b6802dfe6afaf23dbd711468bbe3.

## Clean replay

From a fresh checkout with Blood set up as in [build.md](../../docs/build.md), `BLOOD_CC=clang-18` and `BLOOD_LIBLLVM` pointing at libLLVM 20.1:

```bash
export BEVM_FRAME=/tmp/bevm-frame BEVM_HOSTED=/tmp/bevm-hosted REVM_FRAME=/path/to/revm-frame
blood check && blood lint
blood test --engine vm && blood test --engine native && blood test --engine native --release
blood build bevm.cli.main --release -o "$BEVM_FRAME"
blood build hosted.cli.main --release -o "$BEVM_HOSTED"
python3 -B tests/test_vm_hosted.py
python3 -B adapters/smoke.py "$BEVM_FRAME" "$REVM_FRAME" "$(mktemp -d)"
python3 -B tests/test_vm_random.py 5000 1 2
bash evidence/state-frames/mutants.sh /tmp/state-mutants
bash tools/ci/verify.sh
```

## Spend and approvals

Issue wall time: about 14 minutes from 02:08:53 UTC, including about 3 for the review fix. Worker effort is about 8 minutes in total, estimated from the lanes' own notes. Tokens and cost are unknown. CI, host review, and scope, security and release approvals are pending with their owners.
