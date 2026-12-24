# S03 · Do a Blood frame and a REVM frame agree step by step?

24 December 2026 · [#3](../../discovery/S03.md) · base bbea60e · code c95d55e2147438c8b64a29a11acc629630f9c455 · prerequisites S01 at ecaf31a and S02 merged in 2316062 · Worker spend 0.02 person-days, from about 10 minutes elapsed including setup, failed builds and this report (8 h/day, cap 2). Host review is not included.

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

Does the comparison notice a fault? [mutants.log](mutants.log) shows three broken copies of the Blood engine. Each is rejected at its first wrong step:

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

[replay.log](replay.log) is the first command run from a fresh clone of c95d55e. For one engine use `python3 -B parity/tools/parity.py smoke -- /tmp/s03/bevm-frame`.

At c95d55e, `verify.sh` exited 0 with 67 repository tests (6 skipped), 10 kit tests and 10,000 toy traces. Five of the skips are the native S03 checks, which `replay.sh` runs and passes. The sixth is S06's. Offline CI checks the committed traces against literal expectations. `tools/blood/check.sh` exited 0 with 8 VM tests and no lint findings.

[red.log](red.log) is the first failing run. It failed because the comparison module did not exist, so it shows an unmet test rather than a wrong EVM result.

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
| SHA-256 | `ed7fd3379ce3dda8496986fe3028d4f8e2ea47fe59e6e5b7b6019f0c51ef65a3` | `f462424b35b040904928b76eac629bb8b0c68f88d7dad8cd2c0e508e195fa037` |

Three clean builds in different directories gave these same digests, the last from a separate clone. `Cargo.lock` starts from REVM's pinned lockfile and adds only `revm-frame`. It keeps the pinned versions of everything else.

Environment: Boat sandbox, Ubuntu 24.04, kernel 7.0.0-44, AMD EPYC 9575F KVM guest, 8 CPUs, glibc 2.39-0ubuntu8.8, Python 3.12.3. The binaries stay in `/home/user/s03/r3` on the worker. They are not evidence on their own and can be rebuilt with the command above.

## For S05

- Call `bevm.execute(fork, code, gas)` in Blood and `Engine::new(spec)` once, then `engine.execute(code, gas)`, in Rust. Each call starts a fresh frame with no I/O or tracing. Neither has a batch loop yet.
- The profiles above differ in CPU target and overflow checks. Match them or report both before comparing times.
- The calls do different setup. REVM copies the code, finds jump destinations and reserves a full stack. BEVM does none of these. Its short dispatch chain also gets slower as handlers are added.

## Assumptions and limits

- Exceptions report zero gas left. REVM's interpreter keeps the balance on some halts, and its caller discards it. The adapter applies that rule.
- Halt causes are recorded but not compared, since the engines name them differently. The Blood tests check BEVM's causes.
- Expected values come from the handover, EIP-7939 and hand arithmetic. No Ethereum fixture or second client was run.
- One x86-64 machine. S02 found that Blood binaries differ across hosts, so compare digests only on a matched image.
- No calls, state, logs, precompiles or jumps in BEVM. No timing was measured.

## Recommendation

Use the REVM adapter for the product and keep Blood as a research branch, as the issue's stop condition sets out. The frame part of G1 has its three matching traces. S05 can start with `exact-42`, `short-42`, `revert-42` and the CLZ frames. Fund more handlers only if S04 or S05 finds an advantage worth testing. The first step would be DUP, SWAP and the 15 remaining smoke frames.

Suggested follow-up outside this issue's paths: link `adapters/replay.sh` from `docs/build.md`. G1 stays with its named owner.
