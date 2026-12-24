# S02 · Can the pinned tools be rebuilt and can the harness fail?

24 December 2026 · [#2](../../discovery/S02.md) · base d0f84a9 · prerequisite S01 at ecaf31a, merged in d0f84a9 · Ubuntu 24.04.4 x86-64. Worker spend 0.02 person-days, from about 10 minutes elapsed including setup, downloads and failed checks (8 h/day, cap 1). Host review is excluded.

**Yes, on this machine and with two conditions.** Build REVM at one fixed path, and pin the libLLVM that Blood loads from the host. All four required faults are rejected. No Ethereum fixture was executed, so this is no evidence of parity.

## Results

| Check | Observed |
|---|---|
| Tags and archives | Blood, REVM and EELS tags resolve to the pinned commits. The Blood and fixture archives match their SHA-256 |
| Blood 0.0.21 | Workspace check, VM test and lint pass. The [tiny program](../../tools/repro/tiny/tiny.blood) passes one VM and one native test. Two clean release builds are identical, `42a3371e…` |
| REVM v120 | Two fresh clones with fresh Cargo homes, built in turn at `/home/user/s02/canon`, give [72 identical rlibs](revm-rlibs.sha256). Upstream `revm-interpreter` tests pass 43/43 |
| Inventory | [357,032 rows by fork and format](inventory.txt). All seven format totals equal `release.json` |
| Frozen selection | Osaka `transaction_test`, no substring filter, **94** cases, SHA-256 `6cd8dfbc…`. A second inventory run gave the same file |
| Execution of that selection | **0/94.** There is no transaction adapter yet |

[lock.json](lock.json) records versions, features, CPU, flags, crypto backends and full digests. [revm-features.txt](revm-features.txt) lists every resolved crate and feature.

| Fault | Exit | Caught by |
|---|---:|---|
| Missing result | 1 | Kit scorer |
| Unsupported case | 1 | Kit scorer |
| Duplicate result | 2 | Kit scorer |
| Changed expected output in a fixture | 2 | New gate |
| Changed expected output in a smoke frame | 1, 234/235 | Kit smoke comparison |
| Shortened selection with matching results | 2 | New gate. The kit alone exits **0** |

[negative.log](negative.log) has the commands, statuses and input digests. The untouched control exits 0. Every status is synthetic, and the smoke check uses an emitter that repeats the kit's own answers. They test the harness only.

## Findings

1. **The kit's scorer never opens a fixture.** It accepts an altered expectation or a shortened manifest, as its README warns. [gate.py](../../tools/repro/gate.py) first checks the manifest digest, the denominator and each case against its upstream `fixture_hash`. Score this selection through the gate.
2. **The Blood release does not pin its code generator.** It loaded the host's libLLVM 20.1 while Clang 18 linked. libLLVM 18.1 repeatably gives a different binary, `bb4b8f60…`, with the same output. `rebuild.sh` now requires 20.1 unless overridden. S03 and S05 should record it.
3. **REVM rlibs depend on the build path.** Builds in two different directories differed, and `--remap-path-prefix` did not fix that. Compare digests only between builds at the same path.
4. **The first Blood rebuild was not clean.** Blood keeps native objects under `HOME/.cache/blood`, so the second build could reuse the first. The scripts now isolate `HOME`, and the digest did not change. `check.sh` had set `BLOOD_CACHE_DIR`, which did not stop it writing under `HOME`.

## Reproduce

Needs Python 3.11+, jq, curl, rustc 1.97.1, Clang 18 and `libllvm20`. Run from the root and use new directories.

```sh
bash tools/ci/verify.sh                         # includes tests/test_repro.py, offline
bash tools/blood/check.sh
bash tools/blood/rebuild.sh /tmp/tiny
bash tools/repro/revm.sh /home/user/s02/canon   # move it aside, repeat, compare rlibs.sha256
bash tools/repro/negative.sh /tmp/negative
# Full archive, 945 MB, about a minute to extract
curl -fL -o /tmp/fixtures.tar.gz 'https://github.com/ethereum/execution-specs/releases/download/tests%40v21.0.3/fixtures.tar.gz'
(cd parity && python3 -B tools/parity.py inventory /tmp/fixtures.tar.gz --fork Osaka --format transaction_test --out /tmp/osaka.jsonl)
python3 -B tools/repro/gate.py extract evidence/S02/osaka-transaction.jsonl /tmp/osaka-fixtures /tmp/fixtures.tar.gz
```

For S03 and S05, `revm.sh DIR` is the REVM setup. Use a path dependency on `DIR/revm/crates/interpreter` and start from `DIR/revm/Cargo.lock`. A scratch crate linked and ran this way with no other package added to the lock.

The red run before the gate existed is in [red.log](red.log), with 6 of 7 checks failing. The upstream doctest step first failed because this image has no `rustdoc` on `PATH`. It passed with 0 doctests after adding the toolchain's `bin` directory. No download was blocked, so no retry is proposed.

## Limits

- One x86-64 virtual machine. Nothing here covers arm64, another host or a different libLLVM patch release.
- The Blood compiler is the tagged release binary. It was not rebuilt from source.
- The REVM build covers `revm-interpreter` with `std`. It has no precompiles, database or transaction handler.
- The gate trusts reported statuses and `lock.json`. A change to either the lock or the gate needs review. CI runs the harness checks but neither native rebuild.
- `evidence/S02/fixtures/` holds the 23 upstream files for the selection, 137 kB, CC0. The archive (`46bd48fb…`) and build outputs stay in `/home/user/s02` on the worker and are not durable.

## Recommendation

Proceed to S03 and S04 with these pins. For G0, QA still needs to review the gate and the S01 targets still need their owners. Suggested follow-up outside this issue's paths: add the libLLVM requirement to `docs/build.md`.
