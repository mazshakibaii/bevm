# A newer libsecp256k1 for signer recovery (#137)

**Unfinished. Nothing has been timed.** 27 December 2026 · Blood 0.0.24 · Clang 18.1.3 · GCC 13.3.0

**Question.** How much of the time by which BEVM trails REVM on the `mixed` block comes from its older libsecp256k1?

**Answer so far.** The newer release gives the same answers. It needs 3% *more* instructions as BEVM compiles it, so a count can't answer the question. The [rule](../../experiments/signatures/RULE.md) for the timing is fixed, and the change is ready at the end of the branch. It ships only if the timing says that it helps.

## Instructions

For one signature, counted with Callgrind 3.22 over the 256 valid signatures. **These are not times.**

| Library | Compiler and flags | Instructions | Against `old` |
|---|---|---:|---:|
| `old`: 0.2.0, Ubuntu's package, which BEVM links now | GCC with the project's assembly. A build of the source with `-O2` needs as many, within 0.1% | 452,698 | 1.000 |
| `crate`: 0.4.1 from `secp256k1-sys` 0.10.1, as in the REVM program | GCC 13.3, `-O3` | 486,939 | 1.076 |
| `ours`: 0.4.1 with the flags of `native/build.sh` | `clang-18`, `-O2` | 466,751 | 1.031 |

- **They stand for the real programs.** The archive with 0.2.0 needs 452,706 for each signature, and the archive with 0.4.1 needs 466,759. On `mixed`, 258 signatures at the counts of `old` and `crate` make 116.8 and 125.6 million, and the [last report](../whole-blocks-hashing/report.md#where-the-work-goes) counted 117.0 and 125.8 million. With the new archive a whole `mixed` block needs 3.62 million more, which is 258 times the difference.
- **Why more can be faster.** 0.2.0 multiplies field elements in handwritten assembly, which is 83% of its instructions. 0.4.1 removed it, because compilers now do better. Its [changelog](https://github.com/bitcoin-core/secp256k1/blob/v0.4.1/CHANGELOG.md) reports 10% less time for verification with GCC 10.5.
- **Other builds, counted only.** 0.6.0 and 0.7.1 with our flags need as many as 0.4.1, within 0.2%. 0.4.1 with `-march=x86-64-v3` needs 403,263, which is 14% fewer. Blood already builds programs for those processors, but the archive runs on any x86-64.

## Equal answers

All three programs, both archives and Python's plain integers agree on 256 valid signatures and [172 edge cases](../../experiments/signatures/cases.py), of which 76 have no key: `r` or `s` of zero or not below the order, a parity over 1, an `r` that is the x of no point, and sums that end at infinity. The edge cases also cover a high `s`, digests of zero and over the order, and products that are the same point.

With the new archive, `tools/release/standalone.sh` passed on a clean commit whose `core` is Git tree `4430191144a3`:

| Check | Result |
|---|---|
| `standalone/*/test.sh`: crypto with the signature vectors, direct, curves, pairing and consumer | 5,166, 647, 359, 4,525 and 1 passed |
| The program for signed transactions | 35 tests passed |
| Transaction corpora of all 15 forks, Osaka and Amsterdam among them | 83,559 cases, the same result for each as in four earlier runs with 0.2.0. The same 12 are `unsupported` |
| Official block tests | All 83,611 passed |
| `run.py --check-only` for whole blocks, with each archive | Geth's results on all three blocks, and the 34 faults refused |

## Which library REVM uses

From `experiments/blocks/revm/Cargo.lock`, the crates' build scripts and the compiler calls that `strace` saw:

- **Signers of a block:** `alloy-consensus` 2.9.1, `secp256k1` 0.30.0, `secp256k1-sys` 0.10.1. It holds commit `1ad5185c`, which is libsecp256k1 0.4.1. The crate's patches rename the symbols and take out memory allocation and printing, none of which recovery uses.
- **The ECRECOVER precompile and type 4 authorities:** `secp256k1` 0.31.1 and `secp256k1-sys` 0.11.0, which holds 0.6.0. The `mixed` block doesn't use them. The [README of the block programs](../../experiments/blocks/README.md#where-they-differ) names only 0.4.1.
- **Flags:** `cc -O3 -ffunction-sections -fdata-sections -fPIC -m64`, the default table sizes, and no assembly. `-C target-cpu=x86-64-v3` of the Rust build doesn't reach the C compiler.

## What changes for BEVM

Nothing in its code. Between 0.2.0 and 0.4.1:

- **Recovery** has the same functions, arguments and return values. In its source one internal call has a new name.
- **The static context** exists in both and is all that BEVM uses. From 0.3.0 it can't be cloned, destroyed or randomised, which BEVM never does. The project calls 0.3.0 incompatible for this reason.
- **Creating a context** with the flags for signing or verifying has been deprecated since 0.2.0. BEVM creates none.
- **The project recommends** `secp256k1_selftest` before the static context is used, in 0.2.0 too. BEVM doesn't call it. It tests only SHA-256, which recovery doesn't use.
- **The configuration header** is gone. Options are now compiler flags, and recovery is the only one that the build sets.
- **Later,** 0.5.0 changed the tables for signing, 0.6.0 removed the scratch space, and 0.7.0 made the pointer to the static context constant and removed three old names. None of them touches BEVM.

## The new archive

| | Before | With 0.4.1 |
|---|---:|---:|
| SHA-256 | `53658eda…` | `09010e65…` |
| Bytes | 9,177,020 | 9,248,308 |

- Before the change, the old script gave the committed archive byte for byte on this machine. The new one gave the same bytes twice, once from fresh downloads.
- **Verified:** the tag `v0.4.1` has a good signature by the key `36C7 1A37 C9D9 88BD E825 08D9 B1A7 0E4F 8DCD 0366`, which the project's `SECURITY.md` lists for Jonas Nick. It names commit `1ad5185c`, and the files of the pinned archive give that commit's Git tree, `c5287e48`.
- **Not verified:** the project publishes no digest of a source archive, so the pinned one is our own, of the archive that GitHub makes. If GitHub ever packs it differently, the build stops. Nothing outside the project confirmed whose key it is.

## Run the timing

On a quiet x86-64-v3 VM, from a clean commit of this branch. The rule needs every step.

```bash
W=$(mktemp -d) e=experiments/signatures
bash $e/build.sh "$W/signatures"
python3 -B $e/test_run.py
python3 -B $e/run.py --count "$W/signatures"
taskset -c 3 python3 -B $e/run.py "$W/signatures" "$W/results"
```

The three timed programs don't link the archive, so part 1 can run on either side of the change. Part 2 is whole blocks twice, with the engine of `HEAD` and each archive. Build the REVM program and the cases by [the steps](../../experiments/blocks/README.md#run) for blocks.

```bash
new=$(git log -1 --format=%H -- standalone/bevm_native/native/libbevm_native.a)
for v in old new; do mkdir "$W/$v" && git archive HEAD | tar x -C "$W/$v"; done
git archive "$new^" standalone/bevm_native | tar x -C "$W/old"
for v in old new; do bash "$W/$v/experiments/blocks/blood/build.sh" "$W/bevm-$v"; done
for v in old new; do
  taskset -c 3 python3 -B experiments/blocks/run.py "$W/bevm-$v/bevm-blocks" "$W/revm/revm-blocks" "$W/geth/cases" "$W/blocks-$v"
done
```

## Limits

- No time, so no conclusion about speed.
- The signatures are random and valid. Recovery isn't constant-time, so others can need slightly more or fewer instructions.
- One compiler version for each build, and one kind of processor.
- The licence notices were compared for the files that the compiler read. Nobody with legal training has reviewed them.

**Next decision.** Whether BEVM's native library takes 0.4.1, by the rule, once both parts have run.
