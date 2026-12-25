# Release readiness (#55)

24 December 2026 · engine `9b908ce` · tested commit `b95f259`

Can one command build the release binaries, prove that every required test ran and tie the result to exact hashes? **Yes, on one Boat VM.** The run passed in 222 s from an environment that was already prepared. It approves nothing. No licence has been chosen, no gate has passed and nothing has been published.

## Result

`bash tools/release/verify.sh NEW_DIR` ran on a clean clone at `b95f259`, which merges the #54 engine at `9b908ce` with the #55 tools.

| Check | Result |
|---|---|
| Osaka `state_test` replay | 14,664 of 14,664 |
| `transaction_test` decoding | 94 of 94 |
| Sample and planted wrong expectations | 20 of 20, and both controls failed as intended |
| Kit frames against REVM | 235 of 235 |
| Blood tests | 372 of 372 in the VM engine, native and native `--release` |
| Cargo tests | 15 passed |
| Python tests | 286 of 293 passed, 7 optional ones did not run |
| Planted engine faults | 5 of 5 caught by the comparison with REVM |

The seven tests that did not run are historical. Six in `test_bench` need the unreleased benchmark binaries or the private S05 timing pairs. One in `test_dvp` needs the settlement runner, which is not part of the engine. [tests.json](../../tools/release/tests.json) names them. Any other skip fails the run.

## Hashes

[engine.sha256](engine.sha256) was the unedited file from that run. The [Blood 0.0.22 run](../toolchain-0.0.22/report.md) replaced it, and so does each later change that moves the binaries. Its header names the commit of its run. CI rebuilds the four Blood programs and requires these digests.

| Other file | SHA-256 |
|---|---|
| `native-precompile` | `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153` |
| `full.jsonl` | `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64` |
| `transactions.jsonl` | `16bdf8f33ddc897c48a1de166b33421b4a6ef0d33263a0b5d00eeb288eb67727` |
| `sample.jsonl` | `e153e531c7c7bcd4a2c5d7c7d06d9a216682bd81816428d17f0775c761eb91e7` |

`native-precompile` embeds build paths, so its hash can differ in another directory.

## Environment, spend and location

| Item | Value |
|---|---|
| Machine | Boat VM with 8 virtual CPUs of an AMD EPYC 4585PX, Linux 7.0.0-44-generic x86_64 |
| Blood | 0.0.21 (`ecd70744`, store vintage `84dcf744`) |
| Code generation | Ubuntu clang 18.1.3 (1ubuntu1), GNU ld 2.42 and `libLLVM.so.20.1` with SHA-256 `4b93481bd1c9d42c0951275dd275d4a9d30db78c309ae2cc0405669bc6dbbf8a` |
| Rust and Python | rustc 1.97.1 (`8bab26f4f`, 2026-07-14), Python 3.12.3 |
| Spend | About 42 dedicated VM minutes, estimated from 07:04 to 07:46 UTC on 24 December 2026. This leaves out host validation and CI. The charges are unknown |
| Raw output | Private Boat archive `bx_9fuh7x52:~/out55/run3/`, as of 24 December 2026. It is not in Git |
| `summary.json` there | SHA-256 `4a593be148a74bf24b4c6c7ae0d15fe17ab0d8741f5949eb342d023eb6da3324` |

The versions come from `summary.json`. The CPU was read on the same VM after the run.

## Which revision was tested

| Revision | What ran | Status |
|---|---|---|
| `df3a94e` | The whole command in 156 s, before the #54 engine | Superseded. Its Blood hashes belong to the older engine |
| `9b908ce` | The host's [separate replay for #54](../transactions/performance/report.md#checks) | Historical. All four Blood hashes and `full.jsonl` equal the ones here |
| `b95f259` | The whole command in 222 s | The run reported above |
| The commit with this report | The four Blood programs were rebuilt and matched `engine.sha256`. The new test passed in the VM and native | The whole command had not run on it when this was written. The host and CI run it |

After `b95f259` this branch merged `main` at `a9c8285`, which adds only documents and evidence to `9b908ce`. It also gained one Blood test in `hashes_tests.blood`, for hash inputs that share one half. The #54 report had listed that gap. The `core/` tree therefore differs from the one named in `engine.sha256`, and a whole run should now count 373 Blood tests.

The [performance results](../transactions/performance/report.md) are those of #54. Nothing was timed again here.

## What changed

- One command prepares pinned dependencies, builds, tests, replays and writes a summary. It fails if a required test did not run.
- CI runs that command unless a pull request is [out of its scope](../../docs/release.md#ci). A `release gate` job fails if the native job fails or is skipped without permission.
- `compare.py` also compares both engines without `--trace`, so the 4,000 random frames now check the fast path against REVM.
- New Blood tests cover quotient correction in the divider and the stack depths of the fast path. Before them, planted faults in DUP7, SWAP9 and the divider passed all 307 Blood tests of that time.
- Python wheels are pinned by SHA-256. The [inventory](../../docs/dependencies.md) lists the crates and their declared licences.
- The packer accepts only a whole verification of the commit it packs, with the binaries recorded here.
- ADRs [2](../../docs/adr/0002-reference-step-and-fast-path.md), [3](../../docs/adr/0003-precompiles-by-restart.md) and [4](../../docs/adr/0004-unsupported-is-not-a-result.md) explain the fast path, precompile restarts and `unsupported`.

## Failures

- **The first whole run failed after 124 s.** The strict runner did not put the repository root on Python's import path, so tests could not import each other. The run stopped without a summary, as intended. `df3a94e` fixed it with a test, and the next run passed. The failed output was not kept, so this comes from the engineer's log.
- One of the older planted faults had changed nothing since #47 because its pattern was stale. It was fixed, and all five are now part of the command.

## Limits

- All of this ran on one x86-64 machine with the pinned toolchain. The CI job had not run when this was written.
- The summary is written by the commit under test. It is not a signature, a security review or an approval.
- REVM uses the same precompile library, so agreement with it says nothing about that arithmetic.
- The checks cover no block fixtures, no other fork and no arm64.
- An existing private preview is a separate, older package. This work did not change or rebuild it, and the results here do not describe it.

## Next decision

The owner must choose a licence and settle the notices before any external release. The host decides on merging after its own review and CI.
