# State sample and harness

Scores a state engine on 20 Osaka `state_test` cases from EELS `tests@v21.0.3`: 12 accepted, 8 refused. The [manifest](../../evidence/state-baseline/manifest.jsonl) was committed before any engine ran. It is a hand-picked sample and says nothing about the other 14,644 Osaka state cases.

## Replay

[EVM replay](../../docs/evm-replay.md) prepares the Python environment, sample, corpus and REVM reference under `$S` and runs the whole corpus. With it, skip the setup below and read `~/sprint` as `$S`. The manual steps are for the 20-case sample.

Run from the repository root. `extract` takes under a minute, checks the archive, each upstream `fixture_hash` and both manifest digests, and needs a new directory.

```sh
uv venv -p 3.12 ~/sprint/stateenv
grep -E '^(trie|rlp|eth-hash|eth-utils|eth-typing|pycryptodome|hexbytes|sortedcontainers|typing-extensions|toolz|cytoolz|lru-dict|pydantic|pydantic-core|annotated-types|typing-inspection)==' \
  experiments/dvp/requirements.txt > /tmp/state-requirements.txt
uv pip install --no-deps -p ~/sprint/stateenv/bin/python -r /tmp/state-requirements.txt
python3 -B adapters/state/extract.py extract ~/sprint/fixtures.tar.gz ~/sprint/osaka
python3 -B adapters/state/harness.py ~/sprint/osaka --engine './engine' \
  --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py" --out results.jsonl
```

For REVM use the [reference](revm/README.md) as `--engine` and add `--reasons adapters/state/revm/reasons.json`.

Add `--check-roots ./eth-trie`, built with `blood build eth_trie_cli.cli.main --release -o ./eth-trie`, to compare the Blood roots case by case. It reads `{id,post,logs}` lines and writes `{id,stateRoot,logsHash}` lines, like [roots.py](roots.py). Give engines `inputs.jsonl` only. `oracle.jsonl` holds the answers.

`python3 -B -m unittest tests.test_state_baseline` runs offline. The root test is skipped without `~/sprint/stateenv` or `BEVM_STATE_PYTHON`.

## Scoring

| Reply | Result |
|---|---|
| `accepted`, with status, gas, logs, both hashes and the complete allocation equal to EELS | `pass` |
| `invalid`, with the expected EELS exception | `pass` |
| `invalid` for another reason, or for a valid transaction | `fail` |
| `invalid` with a reason no table entry explains | `fail`, `unclassified-rejection` |
| `unsupported` or `error` | kept as such, never a rejection |
| No reply, or a malformed one | `error` |
| Non-zero exit or timeout | `crash` or `timeout` for every case |

`reason` must begin with the EELS name, such as `NONCE_MISMATCH_TOO_LOW`, or match a `--reasons table.json` entry. That file maps a regular expression for the whole reason to an EELS name, for example `{"nonce \\d+ too low, expected \\d+": "NONCE_MISMATCH_TOO_LOW"}`. Review that table like an expected value.

Exit 0 means all cases passed and 1 means some did not. Exit 2 means the run cannot be scored: changed inputs, unknown or repeated ids, or a reference root that disagrees with EELS. Results carry the kit's `key`.

## Limits

- `output` is checked for form only. State fixtures publish no return data.
- Inputs carry no chain id, so extraction accepts chain 1 only.
- The upstream fixture hash covers its test private key. The key is dropped after that check, so inputs and oracle are pinned by their own digests.
- Blob, access-list and set-code transactions are not in the sample.

## Full Osaka corpus

[corpus_freeze.py](corpus_freeze.py) freezes all 14,664 Osaka `state_test` fixtures, one line per post variant, in the format above. [corpus_score.py](corpus_score.py) scores them in batches under the same rules. Keep the corpus out of Git and compare it with the [recorded digests](../../evidence/osaka-corpus/summary.json).

```sh
python3 -B adapters/state/corpus_freeze.py freeze ~/sprint/fixtures.tar.gz ~/sprint/corpus29
python3 -B adapters/state/corpus_freeze.py check ~/sprint/corpus29 --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py"
python3 -B adapters/state/corpus_score.py ~/sprint/corpus29 \
  --engine ./engine --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py" \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json \
  --out results.jsonl --summary summary.json
```

- **Amsterdam:** `freeze --fork Amsterdam` freezes that fork's 16,907 fixtures instead. Score them with `--pins evidence/amsterdam-corpus/summary.json`. The [report](../../evidence/amsterdam-corpus/report.md) has the first scores.
- **Forks before Osaka:** `freeze ARCHIVE FOLDER --older` reads the archive once and freezes all 13, Frontier to Prague, each into its own folder, such as `FOLDER/tangerinewhistle`. `--fork TangerineWhistle` freezes one alone, with the same bytes. Score one with `--pins evidence/older-forks-corpus/tangerinewhistle.json`. The names are those of EELS, so Petersburg is `ConstantinopleFix`. The [report](../../evidence/older-forks-corpus/report.md) has the scores, times and sizes.
- **Outcomes:** each case is `pass`, `fail` (mismatch or wrong refusal), `unsupported`, `crash`, `timeout` or `error` (missing or malformed). Non-passes carry a class with actual and expected values. Exit 1 on any of them.
- **Binding:** the folder must match its own `summary.json` and the recorded digests, by hash and by count, or the run exits 2. Fixtures the freeze could not convert score `unsupported`. `--pins` names another reviewed record. Only the #21 sample, `~/sprint/osaka --manifest evidence/state-baseline/manifest.jsonl`, runs without a summary.
- **Before Byzantium** a receipt has a state root instead of a status. The oracle's `success` is then null, and the score doesn't compare the engine's `success`.
- **Targeted runs:** add `--key KEY_OR_CASE_ID`, `--group prague/eip7702_set_code_tx` or `--rerun results.jsonl`. The output always states how many of the manifest's cases were selected.
- **Negative controls:** [corpus_fault.py](corpus_fault.py) wraps an engine, or the `--check-roots` command, and spoils one case.
- **Reasons:** [corpus_reasons.json](corpus_reasons.json) names exceptions for REVM's wording. It was written after seeing REVM's messages.
