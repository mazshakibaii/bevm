# Blood 0.0.24

27 December 2026 · base `1e1e1b0`

**Question.** Can Blood 0.0.24 build BEVM in place of 0.0.22 without changing a result?

**Answer.** Yes. Every official test gives byte for byte the answer that it gave with 0.0.22. No source of BEVM changed.

## What changed

- `core/` and `standalone/` have no edit for the new compiler. `blood rewrite --to 0.0.24 --from 0.0.22` would change no file.
- The pins, the guides that name the version and the agent skill moved to 0.0.24. Benchmarks and older reports still name the compiler that they used.
- `blood --version` no longer prints the hash of the release. The package check now asks for the store vintage, `e480e909`.
- Four comments said that `XDG_CACHE_HOME` doesn't move native objects. In 0.0.24 it does, so they are gone. The scripts still set `BLOOD_OBJ_CACHE`.
- **Blood now refuses a store or cache inside the workspace that it builds.** This is the one change that broke scripts here: `adapters/mutants.sh`, `adapters/fuzz/faults.sh` and five build scripts in `experiments/`. The first CI run found it, in the planted faults. Their stores are now beside the workspace. Some older scripts in `experiments/` still have theirs inside and need the compiler that their report names.
- 0.0.23 and 0.0.24 each refuse a project that pins an older compiler than themselves, unless `BLOOD_TOOLCHAIN` is set. So `examples/embed` moved to 0.0.24 too. It still takes BEVM `v0.2.0`. The replays of `evidence/block-read` and `evidence/block-roots` now copy the pin of the checkout instead of writing their own.

## Official tests

The [whole verification](https://github.com/mazshakibaii/bevm/actions/runs/52065786776) ran in CI on `e66700d` and reused no earlier result. The [comparison run](https://github.com/mazshakibaii/bevm/actions/runs/52058674157) is that of `3420830`, the last one of the same tests with 0.0.22.

| Tests | Result with 0.0.24 | Digest of the answers |
|---|---|---|
| Osaka transactions | 14,664 of 14,664 | The same, `33667809...` |
| Amsterdam transactions | 16,907 of 16,907 | The same, `38b57327...` |
| `bevm-signed` on all 15 forks | 83,571 cases, 12 of them `unsupported` as before | The same for each fork |
| Block tests | 83,611 of 83,611 | The same, `e8c195fc...` |

The first run, on `65bfb49`, failed in the planted faults for the reason above. The logs of the precompile bridge differ in their times and in nothing else.

## Result on the development machine

| Check | Result |
|---|---|
| `blood check`, `blood lint` | Clean |
| Blood tests, native and in the VM | 736 of 736 each |
| `bash tools/ci/verify.sh` | Passed |
| `bash tools/ci/embed.sh`, projects outside the workspace | Passed |
| `bash tools/release/verify.sh NEW_DIR --prepared S --pin-linker --expect evidence/release-readiness/engine.sha256`, at `205c258` | Verified in 781 s, with every strict test on the native programs |
| Two builds of the four binaries from empty stores | The same digests |

## Binaries

| Program | Blood 0.0.22 | Blood 0.0.24 |
|---|---|---|
| `bevm-frame` | `9bd3bb32...` | `dc407f19...` |
| `bevm-tx` | `c5b049a4...` | `716c340a...` |
| `eth-trie` | `8f446b17...` | `981bd432...` |
| `eth-tx` | `9bc66144...` | `0a2302dc...` |

[engine.sha256](../release-readiness/engine.sha256) has the whole digests. Later changes to the engine replace that file.

## Environment

| Item | Value |
|---|---|
| Blood | 0.0.24 (store vintage `e480e909`), linux-x86_64 archive `e17a8736...`, linux-arm64 archive `668b100f...`. Both match `SHA256SUMS.txt` of the release |
| Code generation | Ubuntu clang 18.1.3, GNU ld and the GCC 13 files of `--pin-linker`, libLLVM 20.1 (`4b93481b...`) |
| Machine | Cloud container, 4 virtual CPUs, Linux x86_64 |

## Limits

- The arm64 archive is pinned by its published digest and was not run.
- Nothing was timed. The published benchmarks used 0.0.22 or 0.0.21.
- The frozen kit still names 0.0.21, per [ADR 0006](../../docs/adr/0006-compiler-pin.md).

**Next decision.** None.
