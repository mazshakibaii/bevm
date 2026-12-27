# Rule for timing signer recovery (#137), written before any timed signature

**Question.** How much of the time by which BEVM trails REVM on the `mixed` block comes from the release of libsecp256k1, and how much from the way it is compiled?

Instructions were counted before this rule was written. No time was.

**Amended on 27 December 2026 (first version: commit `ad8b72c`), after the instruction counts and before any time.** The amendment adds a fourth library, `v3`, with two comparisons and a third run of whole blocks, and it replaces the decision by one for two candidates. The reason is the count: with `-march=x86-64-v3` our build of 0.4.1 needs 14% fewer instructions, and Blood builds programs for those processors unless told otherwise. The primary comparison, the thresholds and the statistic are as they were.

## Part 1: recovery alone

- **Programs:** one source, [recover.c](recover.c), with the same calls as BEVM's native library, linked with each of four libraries:

  | Name | Library | Compiler and flags |
  |---|---|---|
  | `old` | 0.2.0 | Ubuntu's package `0.2.0-2` as it is, which BEVM links now |
  | `crate` | 0.4.1, from `secp256k1-sys` 0.10.1 | GCC 13.3 and the flags that the crate's build script gives it, as in the REVM program |
  | `ours` | 0.4.1, from the project | `clang-18` and the flags for C in BEVM's `native/build.sh` |
  | `v3` | 0.4.1, from the project | As `ours`, and `-march=x86-64-v3` |

- **Five comparisons:** `ours/old` is what BEVM would gain, and **primary**. `crate/old` is the difference between BEVM and REVM today. `ours/crate` is the compiler and its flags with the release held still. `v3/old` is what BEVM would gain with the flag, and `v3/ours` is the flag alone. All five are published whatever they show.
- **Input:** the 256 valid signatures of [cases.py](cases.py), all with a low `s` and each by another key. Python makes them with plain integers.
- **Timed:** from digest, r, s and parity to the 64 bytes of the key. **Not timed:** process start, reading the input, comparing the keys, Keccak.
- **Batch:** a new process makes one untimed pass over the 256 signatures and then N timed ones. After the timer it compares every key with the one from Python.
- **Equal work first:** all four programs must give the expected answer for each of the 256 valid signatures and the 172 edge cases, of which 76 have no key. Any difference ends the run as `invalid`, with no retry.
- **Machine, size, pilot, pairs, control, statistic and retry** are those of the [rule for whole blocks](../blocks/RULE.md), from the same code: one quiet x86-64-v3 VM and one CPU, N for about 105 ms on the faster program, at least 50 ms for every batch, 36 pairs in strictly alternating order AB and BA, every pair index visiting all five comparisons, the median of paired ratios, and its 95% interval from 5,000 resamples with seed 20261223. In the control the second program of each comparison runs against itself first, and every interval must lie inside 0.95 to 1.05. Only a failed control allows one repeat.
- **Faster** means that the whole 95% interval is below 0.98. **Slower** means that it is above 1.02. Anything else is `no difference that counts`, because the same code can move by a percent or two when a linker places it elsewhere.
- **Invalid:** a wrong answer, a batch over its time limit, or a program, input or script that changed during the run. **Inconclusive:** two failed controls, or a batch under 50 ms in the comparison.

## Part 2: whole blocks

- Three runs of [experiments/blocks/run.py](../blocks/run.py) under [its rule](../blocks/RULE.md), unchanged, against the same REVM program and cases. BEVM has the archive with `old`, then the one with `ours`, then the one with `v3`. All three come from the same engine, compiler and linker, so that only the archive differs.
- All three run whatever part 1 shows, and all 18 results are published.
- **Share of the gap,** on `mixed whole`, for `ours` and for `v3`: (ratio of `old` − ratio of the candidate) ÷ (ratio of `old` − 1). It is given only if both runs are `valid`, their intervals don't overlap, and REVM's median time moved by less than 2% between them.

## Decision

A candidate, `ours` or `v3`, **helps** if both hold:

1. Part 1 is `valid` and the candidate is faster than `old` in it.
2. On `mixed whole` the runs of `old` and of the candidate are `valid`, and the candidate's interval lies wholly below that of `old`.

| What helps | What BEVM's native library takes |
|---|---|
| Neither | 0.2.0, as now |
| Only `ours` | `ours` |
| Only `v3` | `v3` |
| Both | `v3` if `v3/ours` is faster in part 1 **and** on `mixed whole` the interval of `v3` lies wholly below that of `ours`. Otherwise `ours` |

- **Why `v3` has to beat `ours` twice:** it takes something away. A program built with `BLOOD_CPU=generic` runs on any x86-64 processor today. With `v3` it would stop with an illegal instruction at the first signature on a processor without x86-64-v3.
- **The owner can rule `v3` out** for that reason, but only before the first timed batch. It is then still timed and published, and the table is read as if `v3` didn't help. After the first timed batch nothing but this table decides.
- If `ours/crate` is slower, the report recommends a test of the crate's compiler and flags. That changes nothing by itself.

**Expected:** 0.4.1 needs 3% more instructions than 0.2.0 with our flags and 8% more with the crate's. With `v3` it needs 11% fewer. Its project measured 10% less time for verification, because it replaced its own assembly with C. So the time should fall although the count rises.

**Records:** no pair is dropped. Every results directory is kept and reported, failed ones included, with the hashes of the programs, the input, the scripts and this rule.

**Meaning:** a `valid` result is about recovery on one CPU of one VM. It says nothing about other processors, about signing, or about whether the library is safe.
