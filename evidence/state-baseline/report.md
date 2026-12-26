# State baseline and Blood commitments (#21)

**Question.** Can we verify a signed Osaka transaction's result, including state root and logs hash, before a Blood stateful interpreter exists?

**Answer.** Yes, for the inputs below. Pinned REVM passes all 20 frozen cases, and the Blood trie reproduces every Osaka state root and logs hash we could compare. **BEVM executed no transaction here.** The Blood program only hashes allocations and logs supplied to it.

## Results

| Check | Expected | Actual |
|---|---|---|
| Frozen sample, REVM with [reviewed reasons](../../adapters/state/revm/reasons.json) | 20 (12 accepted, 8 invalid) | 20 pass, 0 missing, mismatched or unsupported |
| Blood roots and logs hashes on REVM's accepted results, same run | 12 | 12 equal to Python `trie`/`rlp` and EELS |
| Blood state roots, all Osaka state cases, fixture post-state supplied | 14,664 | 14,664 |
| Blood logs hashes, same run | 14,664 | 13,849 compared and equal, 815 not compared (no receipt logs) |
| REVM on all Osaka state cases | 14,664 | 13,849 accepted and equal, 814 invalid as expected, **1 unsupported** |

The full REVM run compares gas, status, logs and complete post-state for accepted cases. For the 814 it checks only that a rejection happened. It exits 1 because of the unsupported case, `test_high_gas_price_paris`: its gas price exceeds alloy's 128 bits and EELS expects a rejection. It is not counted as a pass.

## Failed runs and red checks

- **Sample before the reason table: 12/20, exit 1.** All eight rejections were `unclassified-rejection`, because REVM uses its own wording. The table was written afterwards from the `Display` text in pinned REVM source. No oracle value changed. Its test failed on all 7 messages first.
- **Altered REVM replies:** wrong gas, post-state and log, an `unsupported` and a missing row each gave 19/20 and exit 1.
- **Trie:** the lane reports 8/8 tests failing on a stub first. Its replay log shows exit 1 for a wrong archive hash, an altered root, a missing file and an RLP length mutant (261 mismatches).
- **Vectors lane:** `verify.sh` exited 1 there with five `test_frames` errors, as `bevm-frame` was not built. It passes here with both frame binaries.

## Checks on the merged tree

| Command | Result |
|---|---|
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test --engine vm`, `--engine native`, `--engine native --release` | 18/18 each, 9 of them `eth_trie` |
| `cargo test --release --locked --offline` in `adapters/state/revm` | 8/8 |
| `tests.test_trie` with `ETH_TRIE` and the pinned Python trie | 7/7 |
| `tests.test_state_baseline` | 15/15 |
| `bash tools/ci/verify.sh` with frame binaries and `stateenv` | 139 run, 125 passed, 14 skipped, plus kit 10/10 |
| The same with an empty `HOME` and environment, as in CI | 139 run, 119 passed, 20 skipped, plus kit 10/10 |

Skips are not passes. CI skips all 7 `test_trie` tests, the Python root test and the REVM adapter. The Blood VM tests do run there.

## Inputs and pins

- **Base** `84b92b4`. **Lanes:** trie `ba46a7f`, vectors `790b8aa`, reference `359bfee`. They merged without conflicts.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`, 2,192 Osaka state files.
- **[Manifest](manifest.jsonl)** `ac36eac0…b919d5`, committed before any engine ran. `inputs.jsonl` `ed556d5e…db8397a`, `oracle.jsonl` `99c1a833…b798cb75b`. A fresh extraction was identical.
- **REVM** v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17` (crate 43.0.3), alloy-consensus 2.9.1, rustc and Cargo 1.97.1, `Cargo.lock` committed. Release: `opt-level=3`, thin LTO, 16 codegen units, stripped.
- **Blood** 0.0.21 (`ecd70744`). `eth-trie` SHA-256 `2b48dad3…f05523e7`, the same from a cold store.
- **Native flags:** `clang-18 -c -O3 -march=x86-64-v3 -ffp-contract=off -ffunction-sections -fdata-sections -fPIC`. Link: `--gc-sections --build-id=none -z relro,-z now -z pack-relative-relocs -s`.
- **Compiler:** Clang and LLVM 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8. A system call trace shows only libLLVM 18.1 loaded. `BLOOD_LIBLLVM` names 20.1.2, but it is unused when `BLOOD_CC` is set.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64 (AMD EPYC, 8 CPUs), Python 3.12.3.

## Replay

Run from the root with Blood on `PATH`, `BLOOD_CC=clang-18` and `S=~/sprint`. The [adapter README](../../adapters/state/README.md) creates `stateenv` and `osaka`.

```sh
blood build eth_trie.cli.main --release -o $S/bin21/eth-trie
(cd adapters/state/revm && CARGO_TARGET_DIR=$S/state-target cargo build --release --locked)
python3 -B adapters/state/harness.py $S/osaka --engine $S/state-target/release/state-reference \
  --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --check-roots $S/bin21/eth-trie \
  --reasons adapters/state/revm/reasons.json --out new-results.jsonl
python3 -B tests/trie_fixtures.py --binary $S/bin21/eth-trie --archive $S/fixtures.tar.gz \
  --sha256 46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24    # 41 s
python3 -I adapters/state/revm/corpus.py $S/state-target/release/state-reference EXTRACTED/state_tests/for_osaka 5
ETH_TRIE=$S/bin21/eth-trie $S/stateenv/bin/python -B -m unittest tests.test_trie
```

**Durability.** The host privately archived `~/sprint/roots21` (lane replay logs) and `~/sprint/run21` (merged results, faults, build traces, and the sample inputs and oracle in `osaka-fresh`) as `runs/evm-sprint/evidence21.tgz`, SHA-256 `3b51aa28eb3a9921c0e78337fbe0a82cac2ded2d228eb2cb906f3a02b653f382`, which the host reports verified on both host and sandbox. That copy outlives this sandbox. It is outside Git and not public. `fixtures.tar.gz` is not in it: fetch EELS `tests@v21.0.3` again and check SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`. Built binaries and environments under `~/sprint` are disposable and rebuilt by the replay.

**Scope.** The host explicitly approved `tests/trie_fixtures.py`, which lies outside the issue's listed paths, to enable the replay.

## Limitations and gaps

- The sample is hand-picked: types 0 and 2 only. Blob, access-list and set-code transactions appear only in the full REVM run.
- `output` is checked for form only, as state fixtures publish no return data. Chain ID is fixed at 1.
- REVM allows creation at an address that holds only storage, unlike EIP-7610. The reference lane reproduced this. It is unpatched and no Osaka state case exposed it. The pinned EELS turned out to do the same ([#101](../engine-fuzz/report.md)).
- `BLOCKHASH` lookups that need history are `unsupported`. There are no system calls, withdrawals or block-level checks.
- The Blood trie is a full rebuild with no proofs, persistence or performance claim. The executor must remove empty accounts. Blood's Keccak is unaudited.
- One machine, x86-64 only. Next: connect a Blood stateful executor to the same inputs.

**Spend.** Issue wall from 02:01:45 UTC to this report: about 14 minutes. Worker effort about 21 minutes as reported, plus about 5 for integration. Cost and token usage are unavailable.
**Approvals pending.** Separate Boat review, host PR and CI, and any gate decision by its named owner. None is claimed here.
