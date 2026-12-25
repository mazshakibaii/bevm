# Blood 0.0.22

24 December 2026 · base `4b25ee5` · tested commit `c0f07c0`

**Question.** Can Blood 0.0.22 build BEVM in place of 0.0.21 without changing a result?

**Answer.** Yes, on one VM. Every required check passed, and the result rows of the Osaka replay are the same bytes as before. The four Blood binaries changed, as a new compiler should cause. `core/` did not change.

## Result

`bash tools/release/verify.sh NEW_DIR --prepared "$S" --pin-linker` passed in 604 s on a clean checkout.

| Check | Expected | Result |
|---|---|---|
| Osaka replay | EELS fixtures | 14,664 of 14,664 |
| Decoding, sample, frames against REVM | EELS fixtures, REVM | 94 of 94, 20 of 20, 235 of 235 |
| Planted wrong expectations | Each must fail its case | 2 of 2 |
| Blood tests in the VM engine, native and native `--release` | Specification values | 379 each |
| Cargo and Python tests | | 15 passed. 294 of 301 passed and the 7 known optional ones did not run |
| `full.jsonl`, `transactions.jsonl`, `sample.jsonl` | Digests of the [0.0.21 run](../release-readiness/report.md#hashes) | Equal |

The Python total is four lower than in the [#72 run](../S72/report.md#release-verification), because the checks of the bundled agent skills went with those skills.

`bash tools/release/standalone.sh NEW_DIR --prepared "$S"` passed in 207 s on the same commit: 14,664 of 14,664 state cases, 30 command line tests, 5,166 crypto calls, 365 BN254 cases, 4,526 BLS12-381 and KZG calls and 391 Blood tests. These are the counts of the #72 run. The program is 7,069,080 bytes with SHA-256 `2e326057ff44ced6aaefdbcd2560903e990ce1978a032e1ae72c6e22264f5d00`.

## Binaries

[engine.sha256](../release-readiness/engine.sha256) was the unedited file of this run. Later changes to the binaries replace it, and its header names the commit of its run.

| Program | Blood 0.0.21 | Blood 0.0.22 |
|---|---|---|
| `bevm-frame` | `1629646c...` | `c610c391...` |
| `bevm-tx` | `6bc464e2...` | `6098e722...` |
| `eth-trie` | `7af0a80b...` | `9372da7b...` |
| `eth-tx` | `27a44e82...` | `f87cde9b...` |

As a control, the base was first built on the same machine with 0.0.21 and the same pinned linker. It gave the recorded 0.0.21 digests for all four. So the difference comes from the compiler, not from the machine.

## Environment

| Item | Value |
|---|---|
| Machine | Cloud container, 4 virtual CPUs of an Intel Xeon at 2.10 GHz, Linux 6.18.44 x86_64 |
| Blood | 0.0.22 (`22a8a91f`, store vintage `97d9c993`), linux-x86_64 archive `f2189452...` |
| Code generation | Ubuntu clang 18.1.3 (1ubuntu1), GNU ld 2.42 and the GCC 13 files of `--pin-linker`, libLLVM 20.1 (`4b93481b...`) |
| Rust and Python | rustc 1.97.1 (`8bab26f4f`), Python 3.13.18 |
| `summary.json` | SHA-256 `abb46403d0ba2b1f56c3d855d2c3993489254b7142542a63aaed0148ba4a40d3`. The raw output was not kept |

## Limits

- One x86-64 machine. The arm64 archive is pinned by its published digest and was not run.
- Nothing was timed here. The [benchmarks](../benchmarks-0.0.22/report.md) were run separately.
- The frozen kit still names 0.0.21, per [ADR 0006](../../docs/adr/0006-compiler-pin.md).

**Next decision.** None. The benchmarks have been repeated.
