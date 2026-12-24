# S02 · Can the pinned tools be rebuilt and can the harness fail?

24 December 2026 · [#2](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S02.md) · base d0f84a9 · prerequisite S01 at ecaf31a, merged in d0f84a9 · Ubuntu 24.04.4 x86-64. Worker spend 0.04 person-days, from about 17 minutes elapsed including setup, downloads, failed checks and review fixes (8 h/day, cap 1). Allow another estimated 0.05 day for host repeats, setup and reviews, giving 0.09 day total.

**Yes, on this machine and with two conditions.** Build REVM at one fixed path or remap its paths, and pin the libLLVM that Blood loads from the host. All four required faults are rejected. No Ethereum fixture was executed, so this is no evidence of parity.

## Results

| Check | Observed |
|---|---|
| Tags and archives | Blood, REVM and EELS tags resolve to the pinned commits. The Blood and fixture archives match their SHA-256 |
| Blood 0.0.21 | Workspace check, VM test and lint pass. The [tiny program](../../tools/repro/tiny/tiny.blood) passes check, lint, one VM test and one native test. Two clean release builds are identical, `42a3371e…` ([log](blood-rebuild.log)) |
| REVM v120 | Two fresh clones with fresh Cargo homes, built in turn at `/home/user/s02/canon`, give [72 identical rlibs](revm-rlibs.sha256). Upstream `revm-interpreter` tests pass 43/43 ([log](revm-paths.log)) |
| Inventory | [357,032 rows by fork and format](inventory.txt). All seven format totals equal `release.json` |
| Frozen selection | Osaka `transaction_test`, no substring filter, **94** cases, SHA-256 `6cd8dfbc…`. A second inventory run gave the same file |
| Execution of that selection | **0/94.** There is no transaction adapter yet |

[lock.json](lock.json) records versions, features, CPU, flags, crypto backends and full digests. [revm-features.txt](revm-features.txt) lists every resolved crate and feature.

| Fault | Exit | Caught by |
|---|---:|---|
| Missing result | 1 | Kit scorer |
| Unsupported case | 1 | Kit scorer |
| Duplicate result | 2 | Kit scorer |
| Changed expected output in a fixture | 2 | Fixture checker |
| Changed expected output in a smoke frame | 1, 234/235 | Kit smoke comparison |
| Shortened selection with matching results | 2 | Fixture checker. The kit alone exits **0** |

[negative.log](negative.log) has the commands, outputs, statuses and input digests, including the 234/235 smoke injection. Both untouched controls exit 0. Every status is synthetic, and the smoke check uses an emitter that repeats the kit's own answers. They test the harness only.

## Findings

1. **The kit's scorer never opens a fixture.** It accepts an altered expectation or a shortened manifest, as its README warns. The [fixture checker](../../tools/repro/gate.py) first checks the manifest digest, the denominator and each case against its upstream `fixture_hash`. Score this selection through the fixture checker.
2. **The Blood release does not pin its code generator.** It loaded the host's libLLVM 20.1 while Clang 18 linked. libLLVM 18.1 repeatably gives a different binary, `bb4b8f60…`, with the same output. `rebuild.sh` now requires 20.1 unless overridden. S03 and S05 should record it.
3. **REVM rlibs depend on the build path unless it is remapped.** The [comparison](revm-paths.log) gives these `librevm_interpreter` digests.

   | Pair | Digests | Identical rlibs |
   |---|---|---:|
   | Same path, built twice | `08482dce…`, `08482dce…` | 72/72 |
   | Two paths | `ee22da8e…`, `ec4ec409…` | 0/72 |
   | Two paths with `--remap-path-prefix` | `6495d9ab…`, `6495d9ab…` | 72/72 |

   **Correction.** Commit 7d69dcb said remapping did not help. That trial passed Cargo an unnormalised `revm-a/../cargo-a` home, so the prefix did not match. The digest at `/home/user/s02/canon` is `f139f899…`, because it is another path.
4. **Blood 0.0.21 ignores `XDG_CACHE_HOME` for native objects.** To repeat the cache check in a disposable Ubuntu container, omit the `BLOOD_OBJ_CACHE` export alone in a copy of `rebuild.sh`, run the two builds there, then inspect `.cache/blood/objs` under the container user's home. In the initial XDG-only trial native objects escaped to that location. The scripts set `XDG_CACHE_HOME`, `XDG_STATE_HOME` and `BLOOD_OBJ_CACHE`, and leave `HOME` alone. The [log](blood-rebuild.log) shows separate object and state files for each build. One file still reaches `HOME`, a random 32-byte `plan.key` that authenticates cached plans. It holds no compiled code, and builds with different keys gave the same binary. The first rebuild in this spike shared an object cache. Isolating it did not change the digest.

## Reproduce

Needs Python 3.11+, jq, curl, rustc 1.97.1, Clang 18 and `libllvm20`. Run from the root and use new directories.

```sh
bash tools/ci/verify.sh                         # includes tests/test_repro.py, offline
bash tools/blood/check.sh
bash tools/blood/rebuild.sh /tmp/tiny
bash tools/repro/revm.sh /home/user/s02/canon   # setup for one build
bash tools/repro/paths.sh /tmp/paths            # same path, two paths, remapped, upstream tests, about 80 s
bash tools/repro/negative.sh /tmp/negative
# Full archive, 945 MB, about a minute to extract
curl -fL -o /tmp/fixtures.tar.gz 'https://github.com/ethereum/execution-specs/releases/download/tests%40v21.0.3/fixtures.tar.gz'
(cd parity && python3 -B tools/parity.py inventory /tmp/fixtures.tar.gz --fork Osaka --format transaction_test --out /tmp/osaka.jsonl)
python3 -B tools/repro/gate.py extract evidence/S02/osaka-transaction.jsonl /tmp/osaka-fixtures /tmp/fixtures.tar.gz
```

For S03 and S05, `revm.sh DIR` is the REVM setup. Use a path dependency on `DIR/revm/crates/interpreter` and start from `DIR/revm/Cargo.lock`. A scratch crate linked and ran this way with no other package added to the lock.

The red run before the fixture checker existed is in [red.log](red.log), with 6 of 7 checks failing. The upstream doctest step first failed because this image has no `rustdoc` on `PATH`. It passed with 0 doctests after adding the toolchain's `bin` directory, which `paths.sh` now does. No download was blocked, so no retry is proposed.

## Host repeat · 24 December

At 70d88aa, `bash tools/ci/verify.sh` exited 0 (11 repository tests, 10 kit tests, 10,000 toy traces). The negative script reproduced all nine expected exit statuses. Re-inventorying the retained archive with the selectors above produced a byte-identical manifest. At the pinned REVM checkout `cargo build --release --locked -p revm` and `cargo test --release --locked -p revm-interpreter` passed (Rust 1.97.1, 43 tests, 0 doctests).

A second x86-64 environment reproduced **within-host** equality but differed from Boat. In a fresh Ubuntu 24.04 container on EPYC 9645 with `BLOOD_CC=clang-18`, run `bash tools/blood/check.sh` and `bash tools/blood/rebuild.sh /home/user/s02/tiny` from the checkout copied to /tmp/bevm. Both exited 0 and both native programs printed 100000. The host retained `runs/S02/host/{one,two}.bin` with SHA-256 `0f827957d862b2c5acabadfbca7a9d7cc1a2cb50b46e51a59dfb71ca92818ccd` and package versions in `versions.txt`. libLLVM 20.1.2 and Clang 18.1.3 match the worker. glibc is 2.39-0ubuntu8.14. `readelf -SW` shows different .text sizes and `readelf -p .comment` shows GCC package revisions 24.04.2 versus 24.04.1. The cause remains unresolved. Restrict results to the recorded machine and build, and require a matched image and repeat before relying on cross-host identity.

## Assumptions

- The pins in `baselines.json` and `release.json` are the intended revisions, and GitHub served the same content to the worker as to other users.
- The upstream `fixture_hash` covers every expected value. The rule was read from the pinned EELS source and reproduces all 94 hashes.
- `transaction_test` is enough for the frozen selection. It is complete for Osaka in that format and says nothing about the 14,664 state tests.
- `revm-interpreter` with `std` is the feature set S03 needs. The scratch crate only checked linking.
- Equal bytes on one machine show repeatability, not that the upstream release is trustworthy.

## Retained artifacts

The host verified all five files below with `sha256sum` after transfer from Boat to the private, Git-ignored `runs/S02/home/user/s02/`. The archive and tiny binaries came from the snapshot, the two rlibs through Boat exec.

| Path | SHA-256 |
|---|---|
| `dl/fixtures.tar.gz` | `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24` |
| `tiny/one.bin`, `tiny/two.bin` | `42a3371eeb0e6f29d8ecc21c05463d5cd2bc8aef8e33d9277e4f5b8f7088689a` |
| `canon-1/revm/target/release/librevm_interpreter.rlib`, `canon-2/…` | `f139f89967ae37d77efc60c1e779dcba42fed854d24959b98a3eb5e91cd5e9d0` |

## Limits

- Two x86-64 environments for the tiny probe, one for the REVM byte comparison. See [hostRepeat](lock.json) for the second build's flags, target, linker and package pins. Cross-host Blood hashes differ. Arm64 and other libLLVM patch levels remain untested.
- The Blood compiler is the tagged release binary. It was not rebuilt from source.
- The REVM build covers `revm-interpreter` with `std`. It has no precompiles, database or transaction handler.
- The fixture checker trusts reported statuses and `lock.json`. A change to either file needs review. CI runs the harness checks but neither native rebuild.
- `evidence/S02/fixtures/` holds the 23 upstream files for the selection, 137 kB, CC0. Other build outputs stay in `/home/user/s02` on the worker and are not durable.

## Recommendation

Proceed to S03 and S04 only within the recorded build profiles. Hold cross-host scoring until the differing Blood builds are explained. For G0, QA still needs to review the fixture checker and the S01 targets still need their owners. Suggested follow-up outside this issue's paths: add the libLLVM requirement to `docs/build.md`.
