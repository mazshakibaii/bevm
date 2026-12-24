# State sample and harness

Scores a state engine on 20 Osaka `state_test` cases from EELS `tests@v21.0.3`: 12 accepted, 8 refused. The [manifest](../../evidence/state-baseline/manifest.jsonl) was committed before any engine ran. It is a hand-picked sample and says nothing about the other 14,644 Osaka state cases.

## Replay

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

Add `--check-roots ./eth-trie`, built with `blood build eth_trie.cli.main --release -o ./eth-trie`, to compare the Blood roots case by case. It reads `{id,post,logs}` lines and writes `{id,stateRoot,logsHash}` lines, like [roots.py](roots.py). Give engines `inputs.jsonl` only. `oracle.jsonl` holds the answers.

`python3 -B -m unittest tests.test_state_baseline` runs offline. The root test is skipped without `~/sprint/stateenv` or `BEVM_STATE_PYTHON`.

## Blood engine

[blood.py](blood.py) joins the transaction decoder, sender recovery from [adapters/tx](../tx/README.md) and the Blood engine into one `--engine` command. It needs the Python environment described there.

```sh
blood build eth_tx.cli.main --release -o ./tx
blood build bevm.tx_cli.main --release -o ./bevm-tx
blood build eth_trie.cli.main --release -o ./eth-trie
python3 -B adapters/state/harness.py ~/sprint/osaka \
  --engine "$HOME/sprint/txenv/bin/python -B adapters/state/blood.py --decoder ./tx --engine ./bevm-tx" \
  --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py" --check-roots ./eth-trie --out results.jsonl
```

- The decoder sees `txbytes` only. The engine sees `id`, `fork`, `env`, `pre` and an explicit `tx` with the recovered sender. For types 0 and 1 the gas price fills both fee fields.
- Decoder refusals and bad signatures are `invalid`. Types 3 and 4 and forks other than Osaka are `unsupported`. Decoded fields that differ from the bytes, or have a wrong width, are `error`.
- Unknown input fields, a crash, a timeout, or a missing, extra or reordered reply exit 2 with no output. The harness scores that as `crash` for every case.
- `--timeout` (25 s) applies to each program. Keep twice that under the harness timeout.
- The decoder's replies carry no id. A swap of two decoded replies is an `error`, because they are checked against the bytes. A swap of two refusals would not be noticed.

`TX_DECODE=./tx python3 -B -m unittest tests.test_state_blood` runs offline with stand-in programs, plus one check with the real decoder.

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
