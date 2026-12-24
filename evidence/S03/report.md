# S03 · Do a Blood frame and a REVM frame agree step by step?

24 December 2026 · [#3](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S03.md) · base bbea60e · first version f0f2ee0 · revised code 99c97c57ee4dc5f96ee805ce81144d6c4c65bb32 · prerequisites S01 at ecaf31a and S02 merged in 2316062 · Worker spend 0.03 person-days at 8 h/day, cap 2: 0.02 for the first version (about 10 minutes elapsed, with setup and failed builds) and 0.01 more for the review fixes (about 5 minutes). Host review and repeats are not included.

**Yes, for the three required frames and five CLZ frames.** Both engines execute the bytecode and match at every step. BEVM is a partial engine: it passes **156/235** kit smoke frames and reports the other 79 as unsupported. That is not parity. REVM passes 235/235.

## Results

| Frame | Gas | Status, both engines | Gas left | Output | Steps |
|---|---:|---|---:|---|---:|
| `exact-42` | 16 | success | 0 | 32 bytes ending `2a` | 6 |
| `short-42` | 15 | exception, out of gas | 0 | empty | 5 |
| `revert-42` | 10000 | revert | 9984 | 32 bytes ending `2a` | 6 |
| `clz-exact` | 7 | success | 0 | empty | 3 |
| `clz-short` | 6 | exception, out of gas | 0 | empty | 2 |
| `clz-zero` | 20 | success | 0 | 256 | 7 |
| `clz-high-bit` | 21 | success | 0 | 0 | 7 |
| `clz-prague` | 10000 | exception, not an opcode in Prague | 0 | empty | 2 |

[traces.jsonl](traces.jsonl) pairs both engines for each frame. A step records program counter, opcode, gas, stack depth, top word and memory size before the instruction. Steps include the implicit STOP. There was **no divergence** in these frames.

| Full kit smoke command | Result | Exit |
|---|---|---:|
| `revm-frame` | 235/235 | 0 |
| `bevm-frame` | 156/235, 79 unsupported, 0 wrong EVM results | 1 |

The 79 are 64 DUP and SWAP frames and 15 using ADD, SUB, DIV, POP, MLOAD, MSTORE8, JUMP, JUMPI, PC, MSIZE or GAS. The 156 frames also agree step by step. 107 of them only check that an unassigned byte or `fe` halts, so the smoke count overstates how much of the EVM BEVM covers.

The replay requires exactly this outcome. [smoke.py](../../adapters/smoke.py) pins both counts, the 235 denominator and the 79 gaps by name. The gaps still fail the kit's own command, and the replay prints that failure. A new gap, a wrong result, a missing row, a crash or a closed gap makes the replay fail until the list and this report are updated.

Does the comparison notice a fault? [mutants.log](mutants.log) shows three broken copies of the Blood engine. Each is rejected at its first wrong step. The PUSH0 fault is also caught in `PUSH0 DUP1`, before the DUP1 that BEVM does not support:

| Fault | Frames caught | First wrong step |
|---|---:|---|
| PUSH0 costs 3 | 8/8 | Gas before the next instruction |
| CLZ allowed in Prague | 1/8 | Step 2 of `clz-prague`, where only BEVM continues |
| MSTORE swaps its low limbs | 3/8 | The final bytes, because traces do not carry memory contents |

## Reproduce

Needs Linux x86-64-v3, Python 3.11+, jq, curl, rustc 1.97.1, Clang 18, `libllvm20` and network access to GitHub and crates.io. Use new directories.

```sh
bash adapters/replay.sh /tmp/s03                            # both clean builds, all checks, about 25 s
bash adapters/mutants.sh /tmp/s03/revm-frame /tmp/s03-bad   # about 7 s
bash tools/ci/verify.sh                                     # offline
```

[replay.log](replay.log) is the first command run from a fresh clone of 99c97c5. It takes about 25 s alone, and that run shared the machine with two others. For one engine use `python3 -B parity/tools/parity.py smoke -- /tmp/s03/bevm-frame`.

`verify.sh` exits 0 with 77 repository tests (6 skipped), 10 kit tests and 10,000 toy traces. Five of the skips are the native S03 checks, which `replay.sh` runs and passes. The sixth is S06's. Offline CI checks the committed traces against literal expectations and the replay's own checks against canned engines. `tools/blood/check.sh` exits 0 with 9 VM tests and no lint findings.

[red.log](red.log) is the first failing run. It failed because the comparison module did not exist, so it shows an unmet test rather than a wrong EVM result.

## Corrections after review

Both faults were in the checks at f0f2ee0. The engines' results did not change.

1. **The replay ignored smoke failures.** With an adapter that crashes only on the smoke input, the replay at f0f2ee0 exits 0 and the revised one exits 1 ([fault.log](fault.log)). It now also requires the new traces to equal the committed ones.
2. **An unsupported opcode hid an earlier divergence.** With PUSH0 costing 3, `PUSH0 DUP1` was reported only as unsupported ([red-review.log](red-review.log)). Every step up to the unsupported opcode is now compared, and a divergence there takes precedence.

`compare.py` now exits 1 for a divergence, 2 for an infrastructure error and 3 for known limits only. Before, a crash in the script could look like a divergence. Both scripts share [one Blood build environment](../../adapters/blood-env.sh). The Blood tests also check the StackOverflow cause at the 1,025th word.

## Unsupported instructions

An unsupported opcode returns `{"id", "status": "unsupported", "opcode"}` and a note on stderr. The adapter then exits 0 so that the kit can count the row, and the kit fails the run. Malformed input, an unknown fork or an extra field such as `expected` exits 2 with no results. A test checks all 256 bytes on both engines against the kit's opcode catalogue.

- **BEVM handles 39 opcodes:** STOP, NOT, CLZ, MSTORE, PUSH0 to PUSH32, RETURN and REVERT.
- **BEVM lacks 110 assigned Osaka opcodes:** ADD MUL SUB DIV SDIV MOD SMOD ADDMOD MULMOD EXP SIGNEXTEND, LT GT SLT SGT EQ ISZERO AND OR XOR BYTE SHL SHR SAR, KECCAK, CALLDATALOAD CALLDATASIZE CALLDATACOPY CODESIZE CODECOPY RETURNDATASIZE RETURNDATACOPY, POP MLOAD MSTORE8 MCOPY JUMP JUMPI PC MSIZE GAS JUMPDEST, DUP1 to DUP16, SWAP1 to SWAP16, and the 36 below.
- **The REVM adapter refuses 36:** ADDRESS BALANCE ORIGIN CALLER CALLVALUE GASPRICE EXTCODESIZE EXTCODECOPY EXTCODEHASH BLOCKHASH COINBASE TIMESTAMP NUMBER PREVRANDAO GASLIMIT CHAINID SELFBALANCE BASEFEE BLOBHASH BLOBBASEFEE SLOAD SSTORE TLOAD TSTORE LOG0 to LOG4 CREATE CALL CALLCODE DELEGATECALL CREATE2 STATICCALL SELFDESTRUCT. REVM implements them. The frame protocol gives no address, block, transaction or state, and REVM's dummy host would answer with invented zeros.

## Builds

| | BEVM | REVM adapter |
|---|---|---|
| Source | [core/bevm](../../core/bevm/frame.blood), `std` only | [adapters/revm](../../adapters/revm/src/lib.rs) on `revm-interpreter` 43.0.2 at 6b2e655b, plus `serde_json` 1.0.149 |
| Compiler | Blood 0.0.21, libLLVM 20.1.2, Clang 18.1.3 | rustc and Cargo 1.97.1, GCC 13.3.0 driver, GNU ld 2.42 |
| Profile | `--release`, x86-64-v3, overflow checks on | REVM's own release profile, baseline x86-64, overflow checks off |
| SHA-256 | `76dd1614be21001bf5347a41f7db3ab8f5386fad86c5edbf3f9bc56f689dd1ec` | `f462424b35b040904928b76eac629bb8b0c68f88d7dad8cd2c0e508e195fa037` |

At f0f2ee0, clean builds in different directories on Boat gave the same digests each time. That BEVM digest was `ed7fd337…`. Only comments in the engine source have changed since, and its digest is now the one above. The REVM adapter's digest is unchanged.

`Cargo.lock` starts from REVM's pinned lockfile and adds only `revm-frame`. It keeps the pinned versions of everything else.

Environment: Boat sandbox, Ubuntu 24.04, kernel 7.0.0-44, AMD EPYC 9575F KVM guest, 8 CPUs, glibc 2.39-0ubuntu8.8, Python 3.12.3. The binaries are not retained. Rebuild them with the command above.

**Word type.** BEVM has its own four-limb `Word`. `uint.U256` at Blood's v0.0.21 tag was checked and has everything needed here, plus full arithmetic. It also needs a `package.lock` at the workspace root, outside this issue's paths, and a package fetch. A trial `blood check` with `BLOOD_OFFLINE=1`, as in CI, refused it without the lock and again with the lock but no fetched copy. It passed once both were present. This slice only needs NOT, CLZ and byte order. Switch to `uint.U256` before adding arithmetic.

## Host repeat of f0f2ee0

These are the host's observations, not the worker's. They cover f0f2ee0 and not the revised code.

- **Environment:** clean Ubuntu 24.04 Docker checkout, Linux 5.15.0-202-generic x86-64, Python 3.12.3. rustc 1.97.1, Clang 18.1.3 and libLLVM 20.1.2 match Boat. libc6 is 2.39-0ubuntu8.14 and gcc-13 is 13.3.0-6ubuntu2~24.04.2, against 2.39-0ubuntu8.8 and 13.3.0-6ubuntu2~24.04.1 on Boat.
- **Same results:** `replay.sh` and `mutants.sh` gave 8 identical paired traces, 156/235 and 235/235, and 3/3 mutants detected.
- **Different binaries:** BEVM `cba0ecad2c40d76b24aec7cf69a8de97b30ffcbeaaa8045b4784e5ba31a5ee9a` and REVM `adcc2fa652b5278e93fe63a7a12713b191482073499529c011d98f1116cb69d3`. The cause has not been established.
- **Older system:** the container's BEVM binary, run directly on an Ubuntu 22.04 host, failed with `GLIBC_ABI_DT_RELR`.
- **Independent probes, inside Ubuntu 24.04, both engines:** 190/190 for pushed bytes 0, 1, 42, 128 and 255 with RETURN and REVERT at gas 0 to 17 and 317. 771/771 for CLZ of zero and every single-bit word with the return tail at gas 20, 21 and 50.

## For S05

- Call `bevm.execute(fork, code, gas)` in Blood and `Engine::new(spec)` once, then `engine.execute(code, gas)`, in Rust. Each call starts a fresh frame with no I/O or tracing. Neither has a batch loop yet.
- The profiles above differ in CPU target and overflow checks. Match them or report both before comparing times.
- The calls do different setup. REVM copies the code, finds jump destinations and reserves a full stack. BEVM does none of these. Its short dispatch chain also gets slower as handlers are added.

## Assumptions and limits

- Exceptions report zero gas left. REVM's interpreter keeps the balance on some halts, and its caller discards it. The adapter applies that rule.
- Halt causes are recorded but not compared, since the engines name them differently. The Blood tests check BEVM's causes.
- Expected values come from the handover, EIP-7939 and hand arithmetic. No Ethereum fixture or second client was run.
- Two x86-64 environments at f0f2ee0, and only Boat for the revised code. Binaries differ between them, so compare digests only on a matched image and build on the system that will run them.
- No calls, state, logs, precompiles or jumps in BEVM. No timing was measured.

## Recommendation

Use the REVM adapter for the product and keep Blood as a research branch, as the issue's stop condition sets out. The frame part of G1 has its three matching traces. S05 can start with `exact-42`, `short-42`, `revert-42` and the CLZ frames. Fund more handlers only if S04 or S05 finds an advantage worth testing. The first step would be DUP, SWAP and the 15 remaining smoke frames.

Suggested follow-up outside this issue's paths: link `adapters/replay.sh` from `docs/build.md`. G1 stays with its named owner.
