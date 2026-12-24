# Jump-destination audit, #54: 1380d7b..dfa9168

**READY on correctness.** No semantic defect found. One documentation fix is needed before merge (F1).
Read through `git show`/`git diff`/`git archive` only. `~/opt54` was not modified.

## Findings

**F1, should fix: docs of the public `Frame` are stale.** `frame.blood:86` adds `priv nearby` to a `pub struct`.
- `RELEASE_NOTES.md:70` and `evidence/performance/build.md:71` say a `Frame` literal needs `scanned`. With a private field, callers outside the namespace should be unable to write the literal at all (inferred, not compiled). Say: use `Frame.new` or `Frame.with_buffers`.
- `RELEASE_NOTES.md:70` and the table at `build.md:68-69` say `starts` covers the scanned prefix, up to each target. Now it can have a 1 past `scanned`, and it can stay empty after valid jumps.
- `build.md:73` (reset both or neither) still holds. A caller that resets both cannot reset `nearby`. That is correct but can go to the full scan sooner.
- `build.md` is evidence for an earlier change, so prefer a dated note there over a rewrite.
- No in-repo code outside `core/bevm` builds a `bevm.Frame` literal.

**F2, nit: `flow.blood:90` "reads no byte twice"** is true of the prefix scan only. Bytes already read by nearby lookups can be read again, and up to 4 vector loads before `.None` are not charged to `nearby`. Total work is still bounded (below).

**F3, optional test:** run `rt_every_gas` on a JUMP and a taken JUMPI with a target >= 32, once with no reaching byte and once with a PUSH-like byte before it. Now the lookup is tested directly at those positions, but the exact-gas landing tests mostly use codes under 32 bytes. Same landing code, so low risk.

## Why it is correct

- **Lane predicate.** Lane j is 32-j bytes before the target. It reaches if op >= 0x7f-j, which is `op > 0x7e-j`. Bytes >= 0x80 are negative, so never match. All 32 x 256 pairs checked.
- **Fast accept.** No byte in the window can cover the target, and PUSH32 is the furthest reach, so the target is an instruction whatever precedes it. False positives only cause a decode.
- **Anchor.** Returned only at 0 or where no byte reaches, so it is always an instruction. Decoding from it is exact. A PUSH that crosses the target gives i > at and a refusal.
- **Bounds.** `at < code.len()` is checked first. The load is `[at-32, at)` with at >= 32. Truncated PUSHes can only move i past the end, and the loops stop at `at`. High limbs are refused before the lookup.
- **Repeats.** `starts` gets a 1 only for proven targets. The prefix scan never clears a correct one.
- **Merged JUMPDEST.** Gas 8/10 exactly leaves pc on the JUMPDEST with 0 gas, so `Frame.step` halts out of gas as before. Refusal changes no register or stack word.
- **Resources.** Charged nearby work stays at or below code length + about 160 bytes, then one linear prefix scan. Uncharged work is at most 4 loads per jump. The table is still at most one byte per code byte, per frame, and is now often not allocated.

## Checks run (CPU 1 only)

- Independent Python model `/tmp/jumpaudit54/m.py`, a transcription of the algorithm against a decode from 0: 22,892 codes, 22,386,196 queries, 0 mismatches. Random, dense PUSH, long runs, nested payloads, truncated tails and 30-33 byte spacing, in forward, reverse, shuffled and repeated order. All three paths were hit: 893,210 fast, 258,949 nearby, 6,793,778 prefix scan or table lookup.
- Blood 0.0.21, archived commit in scratch, `blood test --engine vm core/bevm/flow_tests.blood core/bevm/run_tests.blood`: 30 passed, 0 failed.

## Not verified

- **Native SIMD.** Neither x86-64-v3 nor arm64 code was built or run. The `std.simd` signatures exist in 0.0.21 and the source has no x86-specific intrinsic. This is the package's first `std.simd` use, so run the flow and run tests with `--engine native` on x86-64, and on arm64 before claiming it there.
- Full Osaka replay, Geth reference, `blood check`, `blood lint` and any performance claim.
