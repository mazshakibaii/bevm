# A newer libsecp256k1 for signer recovery (#137)

**Unfinished. Nothing has been timed.** 27 December 2026 · Blood 0.0.24 · Clang 18.1.3 · GCC 13.3.0

**Question.** How much of the time by which BEVM trails REVM on the `mixed` block comes from its older libsecp256k1?

**Answer so far.** The newer release gives the same answers. It needs 3% *more* instructions as BEVM compiles it, and 11% fewer when it is compiled for x86-64-v3. A count can't answer the question. The [rule](../../experiments/signatures/RULE.md) for the timing is fixed. Two archives are ready, and at most one of them ships.

## Instructions

For one signature, counted with Callgrind 3.22 over the 256 valid signatures. **These are not times.**

| Library | Compiler and flags | Instructions | Against `old` |
|---|---|---:|---:|
| `old`: 0.2.0, Ubuntu's package, which BEVM links now | GCC with the project's assembly. A build of the source with `-O2` needs as many, within 0.1% | 452,698 | 1.000 |
| `crate`: 0.4.1 from `secp256k1-sys` 0.10.1, as in the REVM program | GCC 13.3, `-O3` | 486,939 | 1.076 |
| `ours`: 0.4.1 with the flags of `native/build.sh` | `clang-18`, `-O2` | 466,751 | 1.031 |
| `v3`: as `ours`, with `-march=x86-64-v3` | `clang-18`, `-O2` | 403,436 | 0.891 |

- **They stand for the real programs.** The archive with 0.2.0 needs 452,706 for each signature, the one with `ours` 466,759, and the one with `v3` 403,444. On `mixed`, 258 signatures at the counts of `old` and `crate` make 116.8 and 125.6 million, and the [last report](../whole-blocks-hashing/report.md#where-the-work-goes) counted 117.0 and 125.8 million. A whole `mixed` block needs 3.62 million more with the archive of `ours`, which is 258 times the difference.
- **Why more can be faster.** 0.2.0 multiplies field elements in handwritten assembly, which is 83% of its instructions. 0.4.1 removed it, because compilers now do better. Its [changelog](https://github.com/bitcoin-core/secp256k1/blob/v0.4.1/CHANGELOG.md) reports 10% less time for verification with GCC 10.5.
- **Other builds, counted only.** 0.6.0 and 0.7.1 with our flags need as many as 0.4.1, within 0.2%.

## Equal answers

All four programs, all three archives and Python's plain integers agree on 256 valid signatures and [172 edge cases](../../experiments/signatures/cases.py), of which 76 have no key: `r` or `s` of zero or not below the order, a parity over 1, an `r` that is the x of no point, and sums that end at infinity. The edge cases also cover a high `s`, digests of zero and over the order, and products that are the same point.

With the archive of `ours`, `tools/release/standalone.sh` passed on a clean commit whose `core` is Git tree `4430191144a3`:

| Check | Result |
|---|---|
| `standalone/*/test.sh`: crypto with the signature vectors, direct, curves, pairing and consumer | 5,166, 647, 359, 4,525 and 1 passed |
| The program for signed transactions | 35 tests passed |
| Transaction corpora of all 15 forks, Osaka and Amsterdam among them | 83,559 cases, the same result for each as in four earlier runs with 0.2.0. The same 12 are `unsupported` |
| Official block tests | All 83,611 passed |
| `run.py --check-only` for whole blocks, with each archive | Geth's results on all three blocks, and the 34 faults refused |

With the archive of `v3`, from a tree that differs only in that archive and its documents: `standalone/crypto` 5,166 passed, `standalone/direct` 647 passed, and all 83,611 block tests passed.

## What `v3` would take away

Does an archive for x86-64-v3 ask anything new of a program? By default no, but there is one exception. `blood guide` says that Blood builds for `x86-64-v3` by default, and that `BLOOD_CPU=generic` builds for any processor.

The [program of an outside project](../../standalone/consumer/main.blood) recovers a signer and calls one precompile of each library. It was built both ways with each archive and run under QEMU 8.2.2, which imitates a processor. This was never tried on a real old one.

| Built with | Archive | Haswell, which has v3 | Nehalem and `qemu64`, without v3 |
|---|---|---|---|
| The default | Any of the three | Works | Illegal instruction, today too |
| `BLOOD_CPU=generic` | `old` or `ours` | Works | **Works** |
| `BLOOD_CPU=generic` | `v3` | Works | **Illegal instruction** |

- **So one thing would break:** a program that links `bevm_native`, was built with `BLOOD_CPU=generic` and runs on a processor without x86-64-v3. It builds and starts, and stops at its first signature. Nothing warns it earlier.
- **No program of this repository is built that way.** The build scripts unset `BLOOD_CPU`, and the guides ask for an x86-64-v3 processor. But `bevm_native` is a public package, and its README promised only x86-64 Linux.
- With `ours` and `BLOOD_CPU=generic`, all 5,166 cases of `standalone/crypto` pass on `qemu64` too.
- The README of the package now says which processors the archive runs on. The commit with the `v3` archive changes that text.

## Which library REVM uses

From `experiments/blocks/revm/Cargo.lock`, the crates' build scripts and the compiler calls that `strace` saw:

- **Signers of a block:** `alloy-consensus` 2.9.1, `secp256k1` 0.30.0, `secp256k1-sys` 0.10.1. It holds commit `1ad5185c`, which is libsecp256k1 0.4.1. The crate's patches rename the symbols and take out memory allocation and printing, none of which recovery uses.
- **The ECRECOVER precompile and type 4 authorities:** `secp256k1` 0.31.1 and `secp256k1-sys` 0.11.0, which holds 0.6.0. The `mixed` block doesn't use them.
- **Flags:** `cc -O3 -ffunction-sections -fdata-sections -fPIC -m64`, the default table sizes, and no assembly. `-C target-cpu=x86-64-v3` of the Rust build doesn't reach the C compiler.

## What changes for BEVM

Nothing in its code. Between 0.2.0 and 0.4.1:

- **Recovery** has the same functions, arguments and return values. In its source one internal call has a new name.
- **The static context** exists in both and is all that BEVM uses. From 0.3.0 it can't be cloned, destroyed or randomised, which BEVM never does. The project calls 0.3.0 incompatible for this reason.
- **Creating a context** with the flags for signing or verifying has been deprecated since 0.2.0. BEVM creates none.
- **The project recommends** `secp256k1_selftest` before the static context is used, in 0.2.0 too. BEVM doesn't call it. It tests only SHA-256, which recovery doesn't use.
- **The configuration header** is gone. Options are now compiler flags, and recovery is the only one that the build sets.
- **Later,** 0.5.0 changed the tables for signing, 0.6.0 removed the scratch space, and 0.7.0 made the pointer to the static context constant and removed three old names. None of them touches BEVM.

## The two new archives

| | Before | `ours` | `v3` |
|---|---:|---:|---:|
| SHA-256 | `53658eda…` | `09010e65…` | `f7a5ef65…` |
| Bytes | 9,177,020 | 9,248,308 | 9,241,644 |

- Before the change, the old script gave the committed archive byte for byte on this machine. The new one gave the same bytes twice for each archive, for `ours` once from fresh downloads.
- In `v3` only libsecp256k1 gets the flag. The two scripts differ in that flag alone.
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

The three timed programs don't link the archive, so part 1 can run on either side of the change. Part 2 is whole blocks three times, with one engine and each archive. Build the REVM program and the cases by [the steps](../../experiments/blocks/README.md#run) for blocks. `$W/archives` needs `old.a`, `ours.a` and `v3.a`, with the digests above. This builds all three programs from `HEAD`, whatever it has merged since:

```bash
for v in old ours v3; do
  mkdir "$W/$v" && git archive HEAD | tar x -C "$W/$v"
  native=$W/$v/standalone/bevm_native/native
  cp "$W/archives/$v.a" "$native/libbevm_native.a"
  (cd "$native" && sha256sum libbevm_native.a > SHA256SUMS)
  bash "$W/$v/experiments/blocks/blood/build.sh" "$W/bevm-$v"
done
for v in old ours v3; do
  taskset -c 3 python3 -B experiments/blocks/run.py "$W/bevm-$v/bevm-blocks" "$W/revm/revm-blocks" "$W/geth/cases" "$W/blocks-$v"
done
```

## Limits

- No time, so no conclusion about speed.
- The signatures are random and valid. Recovery isn't constant-time, so others can need slightly more or fewer instructions.
- One compiler version for each build, and one kind of processor.
- The licence notices were compared for the files that the compiler read. Nobody with legal training has reviewed them.

**Next decision.** First, before any time: whether the owner rules `v3` out for the programs that it would break. Then the rule decides between 0.2.0, `ours` and `v3`.
