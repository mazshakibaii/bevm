# A newer libsecp256k1 for signer recovery (#137)

27 December 2026 · Blood 0.0.24 · Rust 1.97.1 · Clang 18.1.3 · GCC 13.3.0 · timed engine `500f779`

**Question.** How much of the time by which BEVM trails REVM on the `mixed` block comes from its older libsecp256k1?

**Answer.** All of it. With libsecp256k1 0.4.1, built for x86-64-v3, **BEVM takes 0.959 times as long as REVM for that whole block, with a 95% interval of 0.957 to 0.965.** With 0.2.0 it took 1.079 times as long in the same session. By the [rule](../../experiments/signatures/RULE.md), which was fixed before any time, BEVM's native library now takes that build. Every run was valid on the first attempt.

**Most of this lead is how the library is compiled.** REVM uses the same release, but its Rust crate builds the library for any x86-64 processor. [What it means](#what-the-times-mean)

**The price:** a program that links `bevm_native` and was built with `BLOOD_CPU=generic` for an older processor now stops at its first signature. [Details](#what-v3-takes-away)

## Recovery alone

Part 1 of the rule. A ratio is the time of the first library over that of the second, the median of 36 pairs.

| Comparison | First | Second | Ratio | 95% interval | Verdict |
|---|---:|---:|---:|---:|---|
| **`ours/old`**, the primary one: the new release | 30.47 µs | 34.75 µs | **0.877** | 0.876–0.877 | Faster |
| `crate/old`: REVM's library against BEVM's until now | 31.10 µs | 34.74 µs | 0.895 | 0.895–0.896 | Faster |
| `ours/crate`: the compiler and its flags | 30.46 µs | 31.10 µs | 0.979 | 0.979–0.980 | Faster |
| **`v3/old`**: the new release with the flag | 29.32 µs | 34.74 µs | **0.844** | 0.844–0.845 | Faster |
| `v3/ours`: the flag alone | 29.32 µs | 30.46 µs | 0.962 | 0.962–0.963 | Faster |

Times are medians for one signature. [Instructions](#instructions) says how each library was built. Faster means that the whole interval is below 0.98. For `ours/crate` it ends at 0.9798, so that verdict is a close one.

## Whole blocks

Part 2: three runs, one for each archive in BEVM, against the same REVM program. A ratio is BEVM's time over REVM's, and over 1 means that BEVM took longer. All 18 results:

| Block | BEVM / REVM with `old` | 95% interval | With `ours` | 95% interval | With `v3` | 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| **`mixed`, whole** | 1.079 | 1.077–1.081 | 0.989 | 0.988–0.990 | **0.959** | **0.957–0.965** |
| `spread`, whole | 1.009 | 1.007–1.011 | 0.947 | 0.945–0.950 | 0.924 | 0.920–0.928 |
| `large`, whole | 0.712 | 0.711–0.714 | 0.688 | 0.687–0.690 | 0.677 | 0.676–0.680 |
| `mixed`, without the state root | 1.089 | 1.088–1.090 | 0.997 | 0.995–0.999 | 0.966 | 0.964–0.972 |
| `spread`, without the state root | 1.110 | 1.108–1.114 | 1.027 | 1.024–1.031 | 0.994 | 0.991–0.996 |
| `large`, without the state root | 1.124 | 1.121–1.127 | 1.035 | 1.033–1.037 | 1.002 | 0.999–1.004 |

The times of one block behind them, as medians of BEVM / REVM:

| Block | With `old` | With `ours` | With `v3` |
|---|---:|---:|---:|
| **`mixed`, whole** | 11.81 / 10.96 ms | 10.81 / 10.93 ms | **10.50 / 10.93 ms** |
| `spread`, whole | 14.62 / 14.48 ms | 13.64 / 14.40 ms | 13.26 / 14.39 ms |
| `large`, whole | 24.99 / 35.09 ms | 23.99 / 34.90 ms | 23.60 / 34.84 ms |
| `mixed`, without the state root | 11.70 / 10.74 ms | 10.70 / 10.72 ms | 10.36 / 10.72 ms |
| `spread`, without the state root | 12.77 / 11.51 ms | 11.76 / 11.48 ms | 11.39 / 11.47 ms |
| `large`, without the state root | 12.16 / 10.82 ms | 11.17 / 10.80 ms | 10.82 / 10.79 ms |

**Share of the gap** on `mixed` whole, as the rule defines it: `ours` closes 114% of it and `v3` 151%. Over 100% means that BEVM went past REVM. The rule's conditions hold. The intervals don't overlap, and REVM's median moved by 0.2% between the runs.

## Decision by the rule

| Condition | `ours` | `v3` |
|---|---|---|
| Faster than `old` in part 1 | Yes | Yes |
| Interval on `mixed` whole wholly below that of `old`, 1.077–1.081 | Yes, 0.988–0.990 | Yes, 0.957–0.965 |
| `v3/ours` is faster in part 1 | | Yes, 0.962–0.963 |
| Interval of `v3` on `mixed` whole wholly below that of `ours` | | Yes |

Both help, and `v3` beats `ours` twice. **So `v3` ships.** The rule let the owner rule it out before the first timed batch, but nobody asked then. The owner approved it after the timing, on 27 December 2026, knowing what it takes away.

## What the times mean

- **The gap was the library.** 258 signatures at the times of part 1 make 8.0 ms of REVM's 10.9 ms. In BEVM they make 9.0 ms with `old` and 7.6 ms with `v3`. That leaves about 2.9 ms for everything else in both programs. This is worked out from two experiments and has no interval.
- **So the lead is not faster Blood code.** A REVM program that built its library with our compiler and flag should catch up on `mixed`. Nobody built or timed one.
- **BEVM leads clearly on `large` only with the state root,** which here covers every account. Ethereum clients update a stored tree instead. Without the root, `large` shows no difference and `spread` 0.6%.

## What the times don't mean

- **The timed engine is `500f779`.** The [state tree](../state-tree/report.md) came in afterwards and changed `core/bevm_block` and `core/eth_trie`. The engine with it was not timed against REVM.
- They cover three synthetic blocks in memory, on one CPU of one Intel VM. They say nothing about AMD, arm64, disk, real chain traffic, tail latency or memory use.
- They say nothing about whether the library is safe, or about signing. BEVM never signs.
- The figures for transactions alone don't change, because they leave signatures out.

## The whole-block criterion of #135

[#135](https://github.com/mazshakibaii/bevm/issues/135) made a block on demand wait for its root, and asked that whole blocks take no longer afterwards. The last published run is from [before it](../whole-blocks-hashing/report.md). The run with `old` is from after it and links the same archive.

| Block | BEVM / REVM before | 95% interval | After | 95% interval |
|---|---:|---:|---:|---:|
| `mixed`, whole | 1.089 | 1.088–1.090 | 1.079 | 1.077–1.081 |
| `spread`, whole | 1.022 | 1.020–1.024 | 1.009 | 1.007–1.011 |
| `large`, whole | 0.721 | 0.719–0.726 | 0.712 | 0.711–0.714 |
| `mixed`, without the state root | 1.096 | 1.095–1.098 | 1.089 | 1.088–1.090 |
| `spread`, without the state root | 1.116 | 1.115–1.117 | 1.110 | 1.108–1.114 |
| `large`, without the state root | 1.130 | 1.128–1.132 | 1.124 | 1.121–1.127 |

- **What it shows:** no sign of a slowdown. Against the same REVM binary, with the same cases, rule and driver, all six ratios are lower than before, by 0.5% to 1.3%.
- **What it can't show:** what the change of #135 did by itself. The runs are hours apart, on engines `741e567` with Blood 0.0.22 and `500f779` with Blood 0.0.24, and other changes lie between them. A small cost of #135 could hide behind a gain from the compiler. The intervals describe one run each and not the difference between two.
- BEVM's own times moved by −0.5% to +0.3%, and REVM's rose by 0.4% to 1.5% with an unchanged binary. That is the size of the noise between runs, so only the ratios are worth comparing.
- The timed program changed too, because `run_block_on_demand` now needs `accept`. A `rootless` time includes that call.

## Controls

A program against itself, which must stay within 0.95 to 1.05. In the runs of blocks that is REVM:

| Block | Run with `old` | With `ours` | With `v3` |
|---|---:|---:|---:|
| `mixed`, whole | 0.999–1.000 | 0.999–1.001 | 0.999–1.002 |
| `spread`, whole | 0.999–1.001 | 0.998–1.001 | 0.999–1.002 |
| `large`, whole | 0.995–1.001 | 0.998–1.002 | 0.999–1.003 |
| `mixed`, without the state root | 0.999–1.001 | 0.998–1.000 | 1.000–1.002 |
| `spread`, without the state root | 0.997–1.000 | 0.999–1.001 | 0.998–1.001 |
| `large`, without the state root | 0.999–1.001 | 0.999–1.001 | 0.998–1.001 |

- In part 1 the second library of each comparison ran against itself. All five intervals lie within 0.999 to 1.001.
- The shortest batch was 103.8 ms, over the 50 ms floor.
- **The primary result drifted in the run with `v3`:** 0.963 in the first 18 pairs and 0.957 in the last 18. Both are below the whole interval of `ours`.
- 2 of the 648 pairs of blocks were more than 5% away from the median of their result. None was dropped.
- The other CPUs were at most 0.4% busy on average. Steal time rose by 0 ticks in part 1, and by 9, 5 and 14 in the three runs of about 28 minutes.

## Instructions

For one signature, counted with Callgrind 3.22 over the 256 valid signatures. **These are not times.**

| Library | Compiler and flags | Instructions | Against `old` |
|---|---|---:|---:|
| `old`: 0.2.0, Ubuntu's package, which BEVM linked until now | GCC with the project's assembly. A build of the source with `-O2` needs as many, within 0.1% | 452,698 | 1.000 |
| `crate`: 0.4.1 from `secp256k1-sys` 0.10.1, as in the REVM program | GCC 13.3, `-O3` | 486,939 | 1.076 |
| `ours`: 0.4.1 with the flags of `native/build.sh` | `clang-18`, `-O2` | 466,751 | 1.031 |
| `v3`: as `ours`, with `-march=x86-64-v3` | `clang-18`, `-O2` | 403,436 | 0.891 |

- **They stand for the real programs.** The archive with 0.2.0 needs 452,706 for each signature, the one with `ours` 466,759, and the one with `v3` 403,444. On `mixed`, 258 signatures at the counts of `old` and `crate` make 116.8 and 125.6 million, and the [last report](../whole-blocks-hashing/report.md#where-the-work-goes) counted 117.0 and 125.8 million. A whole `mixed` block needs 3.62 million more with the archive of `ours`, which is 258 times the difference.
- **More instructions, less time.** `ours` needs 3% more than `old` and takes 12% less time. 0.2.0 multiplies field elements in handwritten assembly, which is 83% of its instructions. 0.4.1 removed it, because compilers now do better. The project's [changelog](https://github.com/bitcoin-core/secp256k1/blob/v0.4.1/CHANGELOG.md) reports 10% less time for verification with GCC 10.5.
- **Other builds, counted only.** 0.6.0 and 0.7.1 with our flags need as many as 0.4.1, within 0.2%.

## Equal answers

All four programs, all three archives and Python's plain integers agree on 256 valid signatures and [172 edge cases](../../experiments/signatures/cases.py), of which 76 have no key: `r` or `s` of zero or not below the order, a parity over 1, an `r` that is the x of no point, and sums that end at infinity. The edge cases also cover a high `s`, digests of zero and over the order, and products that are the same point.

With the archive that ships, `v3`, `tools/release/standalone.sh` passed on the clean commit `86df9cb`, which has the state tree:

| Check | Result |
|---|---|
| The archive | A build from the pinned sources gives the committed bytes |
| `standalone/*/test.sh`: crypto with the signature vectors, direct, curves, pairing, consumer and `bevm diff` | 5,166, 647, 359, 4,525, 1 and 7 passed |
| The program for signed transactions | 35 tests passed |
| Transaction corpora of all 15 forks, Osaka and Amsterdam among them | 83,559 cases, the same digest of all results for each fork as in earlier runs with 0.2.0. 83,547 of them pass, and the same 12 are `unsupported` |
| Official block tests | All 83,611 passed |
| `run.py` for whole blocks, before it timed each archive | Geth's results on all three blocks, and the 34 faults refused |

The same script passed with `ours` before the state tree came in.

## What `v3` takes away

Does an archive for x86-64-v3 ask anything new of a program? By default no, but there is one exception. `blood guide` says that Blood builds for `x86-64-v3` by default, and that `BLOOD_CPU=generic` builds for any processor.

The [program of an outside project](../../standalone/consumer/main.blood) recovers a signer and calls one precompile of each library. It was built both ways with each archive and run under QEMU 8.2.2, which imitates a processor. This was never tried on a real old one.

| Built with | Archive | Haswell, which has v3 | Nehalem and `qemu64`, without v3 |
|---|---|---|---|
| The default | Any of the three | Works | Illegal instruction, today too |
| `BLOOD_CPU=generic` | `old` or `ours` | Works | **Works** |
| `BLOOD_CPU=generic` | `v3` | Works | **Illegal instruction** |

- **So one thing breaks:** a program that links `bevm_native`, was built with `BLOOD_CPU=generic` and runs on a processor without x86-64-v3. It builds and starts, and stops at its first signature. Nothing warns it earlier.
- **No program of this repository is built that way.** The build scripts unset `BLOOD_CPU`, and the guides ask for an x86-64-v3 processor. But `bevm_native` is a public package, and before this change its README asked only for x86-64 Linux.
- With `ours` and `BLOOD_CPU=generic`, all 5,166 cases of `standalone/crypto` pass on `qemu64` too.
- The [README](../../standalone/bevm_native/README.md#the-archive) of the package and the [guide](../../docs/standalone.md#use-from-blood) now say so.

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

## Inputs

| Item | Value |
|---|---|
| Machine | One x86-64 cloud VM with 4 virtual CPUs of an Intel Xeon, Linux 6.18.44, everything pinned to CPU 3 |
| Time | Part 1 from 06:55 to 06:56 UTC, at commit `daf9dfc`. Part 2 from 09:21 to 10:45 UTC, at commit `500f779` |
| BEVM | Three programs from `500f779`, which differ only in the archive. Blood `--release`, x86-64-v3 |
| REVM | 43.0.3 with alloy-evm 0.39.0, the binary of the [last whole-block run](../whole-blocks-hashing/report.md#inputs). It has the settings of [a Reth release](../benchmarks-fast-revm/report.md#how-reth-builds-its-releases): full LTO, one codegen unit, x86-64-v3, jemalloc, assembly Keccak and a process-wide table of recent hashes |

| Program | SHA-256 |
|---|---|
| `revm-blocks` | `43b9398c975c787d77c049672dab3c1c2f1a5f0bd6d9af4d9118556a7e21302e` |
| `bevm-blocks` with `old` | `f5258dfb39f2d4cfab888a72475af74e7ad294249dbf001de4ffe57d7b93f746` |
| `bevm-blocks` with `ours` | `52995a9d05dfc104b9cd133ed2669a465bc456b8f7fc786a55553ddcb1b84757` |
| `bevm-blocks` with `v3` | `9bff6919e4121639d44744a3fd40c2dca1638329631ad283e760d0041796f6db` |

Every batch, control and hash of an input is in [signatures.json](signatures.json) for part 1, and in [blocks-old.json](blocks-old.json), [blocks-ours.json](blocks-ours.json) and [blocks-v3.json](blocks-v3.json) for part 2. The drivers' output is in the `.log` file beside each. These are all the runs that were made.

## Run the timing

Check out `500f779` on a quiet x86-64-v3 VM. The rule needs every step.

```bash
W=$(mktemp -d) e=experiments/signatures
bash $e/build.sh "$W/signatures"
python3 -B $e/test_run.py
python3 -B $e/run.py --count "$W/signatures"
taskset -c 3 python3 -B $e/run.py "$W/signatures" "$W/results"
```

The programs of part 1 don't link the archive. Part 2 is whole blocks three times, with one engine and each archive. Build the REVM program and the cases by [the steps](../../experiments/blocks/README.md#run) for blocks. `$W/archives` needs `old.a`, `ours.a` and `v3.a`, with the digests above. They are the committed `libbevm_native.a` of `0e15e03`, `500f779` and `b0ed5d8`. This builds all three programs from `HEAD`:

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

- The signatures are random and valid. Recovery isn't constant-time, so others can need slightly more or fewer instructions.
- One compiler version for each build, and one kind of processor.
- The licence notices were compared for the files that the compiler read. Nobody with legal training has reviewed them.
- Whether Reth's releases compile libsecp256k1 for x86-64-v3 was not established. Its [workflow](https://github.com/paradigmxyz/reth/blob/v2.12.1/.github/workflows/release.yml#L102) sets flags for Rust only.
- [What the times don't mean](#what-the-times-dont-mean) has the limits of the timing.

**Next decision.** Whether to time whole blocks again with the state tree in the engine.
