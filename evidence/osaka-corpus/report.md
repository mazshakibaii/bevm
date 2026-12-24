# Full Osaka state corpus (#29)

**Question.** Can the harness freeze and score every pinned EELS Osaka `state_test`, not just the 20-case sample, and does pinned REVM agree?

**Answer.** Yes for the harness. REVM passes **14,661 of 14,664**, and the run exits 1. The other three are one unsupported case and two refusals whose reason cannot be identified. Blood computed state roots and log hashes only. **No Blood transaction execution is claimed.**

## Results

| Check | Expected | Observed |
|---|---:|---:|
| Fixtures, files, variants | 14,664 / 2,192 / no published variant total | 14,664 / 2,192 / 14,664, no fixture unsupported |
| Accepted cases, REVM | 13,849 | 13,849 pass, including gas, status, logs, allocation and root |
| Invalid cases, REVM | 815 | 812 pass, 2 `unclassified-rejection`, 1 `unsupported` |
| Crash, timeout, missing, mismatch, batch faults | 0 | 0 |
| Python trie against EELS roots and log hashes | 14,664 | 14,664 |
| Blood trie on REVM's accepted post states | 13,849 | 13,849 |
| Second freeze | 4 identical files | 4 identical files |
| #21 sample, original harness | 20 | 20 |

**Non-passes.** All three transactions are invalid in EELS. None is excused, and [summary.json](summary.json) has the keys.

| Test | REVM adapter said | Why it does not pass |
|---|---|---|
| `test_create_blobhash_tx` | `unexpected length` | Wanted `TYPE_3_TX_CONTRACT_CREATION`. The message is too generic to map |
| `test_contract_create` | `unexpected length` | Wanted `TYPE_4_TX_CONTRACT_CREATION`. Same message |
| `test_high_gas_price_paris` | `unsupported`, `overflow` | The adapter cannot represent the value |

**Reason table.** With #21's table alone, REVM scores 14,582, with 81 `unclassified-rejection`. [corpus_reasons.json](../../adapters/state/corpus_reasons.json) explains 79 more. It was **written after seeing REVM's messages**. Its 14 patterns match message wording, not fixtures. Integration listed all 79 replies against EELS: every pattern is used and none maps to an unexpected exception. The least specific are the decoder's `invalid bool value` (16) and `invalid parity value` (3), read as signature errors. Independent review is still needed. It cannot affect accepted cases.
**Negative controls.** `corpus_fault.py` spoiled case `10762a2166a281b7` in the 758-case `prague/eip7702_set_code_tx` group. That group scores 757 unspoiled. Each control scored 756, exited 1 and named the case: `gas-used`, `state-root`, `logs`, `rejected-valid`, `unsupported`, `missing`, `engine-crash`. With the same case's Blood root spoiled instead (`root`), the group also scored 756 and exited 1, class `check-roots`.

## Red and green

- **Workers:** both reported red first, not replayed here. **Fault wrapper:** 7 of 7 subtests failed without it, then passed.
- **Review fault:** the scorer ignored `summary.json`. All three files cut to 6 cases scored 6/6, exit 0. It now checks digests and counts against that file and the committed [summary.json](summary.json), and exits 2. Unconverted fixtures score `unsupported`, tested with synthetic chain-5 variants. The full rerun is unchanged.
- **Merge fault:** the first combined `verify.sh` failed with 165 run, 1 error. `test_corpus_freeze` left its `harness` module loaded, which broke `test_dvp`. The test now unloads it.

| Command | Result |
|---|---|
| `bash tools/ci/verify.sh` with native binaries | 195 run, 187 passed, 8 skipped, plus kit 10/10 |
| `tests.test_corpus_freeze`, `tests.test_corpus_score` | 6/6, 16/16 |
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test --engine vm`, `--engine native` | 62/62 each |
| `cargo test --release --locked --offline`, REVM adapter | 8/8 |
| `tests.test_trie` and `tests.test_state_baseline` in `stateenv`; `tests.test_tx` with native `eth-tx` | 22/22; 17/17 |
| `framebuild`, then `adapters/smoke.py` | 235/235 for each engine, all steps agree |

Skips: 6 need S05 binaries or raw pairs, 1 needs `DVP_RUNNER`, 1 needs the pinned trie (run separately above).

## Inputs and pins

- **Base** `a5774b9`. **Lanes:** freeze `7300ca4`, score `2da6e37`. No textual conflicts.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **Corpus SHA-256:** inputs `f7ea61d9c4bfbd0bc8b82c3940c75fab05783d6228db40bdcb6e1283a96985fc`, oracle `10757da2e6207c9003d36c8abb7e76c8ed47c74febfe9f49dd547f60993a61a3`, manifest `976c2dc9299040c193377d7bfdde28aa116260758e40eeddabd9b26f17837162`.
- **REVM** v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`, rustc and Cargo 1.97.1, binary `b3d64ea32a9a9e8c490fdd3fa47f1c3e8ddf5261ce9b785188584bf04885fc16`. Rebuilt offline with cached dependencies.
- **Blood** 0.0.21 (`ecd70744`), `eth-trie` `e345a9bad21585cd9d39962f7d839483c09e63ebba67a72a554c85162ef81aa8`, the same from a cold store. #21 recorded `2b48dad3…`. The cause of that difference was not investigated.
- **Native flags:** `clang-18 -c -O3 -march=x86-64-v3 -ffp-contract=off -ffunction-sections -fdata-sections -faddrsig -fPIC`. Link: `--gc-sections --build-id=none -z relro -z now -z pack-relative-relocs -s`. **Compiler:** Clang and LLVM 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8. `BLOOD_LIBLLVM` names LLVM 20.1.2, which #21 found unused with `BLOOD_CC` set.
- **Host:** Ubuntu 24.04.4, Linux 7.0.0-44-generic, x86-64 (AMD EPYC, 8 CPUs), Python 3.12.3.

## Replay

From the root with Blood on `PATH`, `BLOOD_CC=clang-18` and `S=~/sprint`. The [adapter README](../../adapters/state/README.md) creates `stateenv` and covers targeted runs. Freeze took 48 s, check 7 s and scoring 37 s.

```sh
blood build eth_trie.cli.main --release -o $S/eth-trie
(cd adapters/state/revm && CARGO_TARGET_DIR=$S/state-target cargo build --release --locked)
python3 -B adapters/state/corpus_freeze.py freeze $S/fixtures.tar.gz $S/new-corpus
python3 -B adapters/state/corpus_freeze.py check $S/new-corpus --roots "$S/stateenv/bin/python -B adapters/state/roots.py"
E="$S/state-target/release/state-reference"
# Control: E="python3 -B adapters/state/corpus_fault.py gas 10762a2166a281b7 $E" and --group prague/eip7702_set_code_tx
# Wrong Blood root: --check-roots "python3 -B adapters/state/corpus_fault.py root 10762a2166a281b7 $S/eth-trie", same group
python3 -B adapters/state/corpus_score.py $S/new-corpus --engine "$E" \
  --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --check-roots $S/eth-trie \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json --out full.jsonl --summary full.json
```

**Private output.** The archive predates the review fixes. `evidence29.tgz`, SHA-256 `4e6d46b47a890d6b8b9a7bac13625b8bef07f8273fc597504de72ae594e939a6`, holds results, controls and logs. `full.jsonl` is `508cb90352b1781168422f8f4987b90d11da5a01e4883c67d10bfc003e5b4594`. The host is to save it as `runs/evm-sprint/evidence29.tgz`, not yet confirmed here. It omits the corpus, which the replay rebuilds.

## Limitations and gaps

- After 20 isolated faults (`--isolate`), remaining bad batches are reported whole. `--timeout` applies per batch.
- State fixtures publish no return data, so `output` is checked for form only. `--pins` can name another record, so check the command used. Block-level behaviour is out of scope.
- One x86-64 machine. CI has no corpus or REVM binary, so it runs only the synthetic corpus tests.

**Spend.** Issue wall from 02:20:45 UTC to this report: about 15 minutes, including review fixes. Aggregate worker effort is estimated at 17 minutes, including integration. Cost and token usage are unavailable. **Approvals pending.** Review of the reason table, re-review of the fixes, separate Boat review, host PR and CI, and any gate decision by its named owner.
