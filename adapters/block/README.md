# Block tests

Scores a block engine on every `blockchain_test` from Paris to Amsterdam in EELS `tests@v21.0.3`: 83,611 tests with 103,098 blocks, on 19 networks. They include the blob parameter updates (BPO) and the changes between forks. The [report](../../evidence/block-corpus/report.md) has sizes, times and what the scorer was tested with.

[standalone.sh](../../tools/release/standalone.sh) does all of the below, and CI runs it on each change to the engine. Every test has to pass. See the [results](../../evidence/block-parity/report.md).

## Run

From the repository root, with the pinned archive as `~/sprint/fixtures.tar.gz`:

```sh
python3 -B adapters/block/freeze.py ~/sprint/fixtures.tar.gz ~/sprint/blocks
python3 -B adapters/block/score.py ~/sprint/blocks --engine ./engine --out results.json
```

`freeze.py` reads the archive once and writes a folder for each network, with `inputs.jsonl` for the engine and `answers.jsonl` for the scorer. Keep both out of Git, and give an engine the inputs only. `score.py` first compares every file that it reads with the [reviewed digests and counts](../../evidence/block-corpus/summary.json).

| Switch | Use |
|---|---|
| `--network Osaka` | Only this network. Repeatable |
| `--id ID_OR_NAME` | Only this test, by its id or its full EELS name. Repeatable |
| `--jobs 4`, `--batch 64` | Engine processes at a time, and the most tests for each. A batch also ends at 32 MiB of input |
| `--timeout 120` | Seconds for each engine process |
| `--isolate 20` | Stop splitting bad batches after this many isolated tests |

Exit 0 means that every selected test passed, 1 that some didn't, and 2 that the run can't be scored, for example because a file changed. `results.json` has the totals, the counts for each network, and every test that didn't pass, with what the engine said and what was expected.

## Protocol

The engine is a program. It reads one JSON object on each line of standard input until the input ends, and writes one JSON line for each to standard output, in any order. Then it exits with 0. A line can have 34 million characters. Messages for people go to standard error.

**Input**

```json
{"id": "3bea0381e0d0e53e", "chainId": 1, "genesis": "0xf90279…",
 "pre": {"0x1111…": {"nonce": "0x00", "balance": "0x05", "code": "0x", "storage": {"0x01": "0x02"}}},
 "blocks": [{"rlp": "0xf90300…", "accessList": null, "fork": "Osaka", "blob": {"target": 6, "max": 9, "fraction": 5007716}}]}
```

| Field | Meaning |
|---|---|
| `id` | Names the test in the reply. It is a hash, because the test's own name often says what is wrong |
| `genesis` | The RLP of the genesis header, the parent of the first block. Its hash is the first of the recent block hashes |
| `pre` | Every account before the first block |
| `blocks` | The blocks in order. Some are invalid, and nothing in the input says which, apart from the four without a list below |
| `rlp` | The whole block as it came: header, transactions, uncles and, from Shanghai, withdrawals. It may not decode |
| `accessList` | The RLP of the access list that came beside an Amsterdam block, right or wrong. The block has only its hash. `null` if the fixture gives none. Under Amsterdam's rules that holds for four blocks, and all four are invalid, so an engine must not read anything into it |
| `fork` | The rules at the block's time: `Paris`, `Shanghai`, `Cancun`, `Prague`, `Osaka` or `Amsterdam`. The networks BPO1 and BPO2 have Osaka's rules |
| `blob` | The blob parameters at the block's time, as numbers. `fraction` is `baseFeeUpdateFraction`. `null` before Cancun |

**Reply**

```json
{"id": "3bea0381e0d0e53e",
 "blocks": [{"status": "accepted"}, {"status": "invalid", "name": "INVALID_GASLIMIT"}],
 "head": "0xbbbb…", "post": {"0x1111…": {"nonce": "0x01", "balance": "0x04", "code": "0x", "storage": {}}}}
```

| Field | Meaning |
|---|---|
| `blocks` | One entry for each block of the input, in order, with exactly these fields: `accepted`, `invalid` with a `name`, or `unsupported` with a `reason` |
| `name` | The EELS exception without its class, so `INVALID_GASLIMIT` for `BlockException.INVALID_GASLIMIT` |
| `head` | The hash of the last valid block, or of the genesis header if there is none |
| `post` | Every account after that block, including those that didn't change. A slot with the value zero counts as absent, and leading zeros don't matter |

- **An invalid block changes nothing.** The next block runs on the state and the parent from before it. In 22 tests a valid block follows an invalid one.
- **`unsupported` means that the engine can't tell.** It is never an Ethereum result. Every later block of the test is then `unsupported` too, and `head` and `post` may be left out.
- An engine that can't read a line leaves out its reply or exits with another code. It must not guess.

[This repository's engine](../../standalone/block/cli.blood) runs each block twice: with `run_block` on the whole state, and with `run_block_on_tree` on a state on demand. That one starts empty and gets from the test's `pre` only what the blocks read. It replies `unsupported` where the two differ, so a full score also says that they agree. See [what that costs](../../evidence/state-tree/report.md).

## Scoring

| Reply | Status | Class |
|---|---|---|
| Every valid block accepted, every invalid one refused for a reason that the test allows, and `head` and `post` equal to the test's | `pass` | |
| An invalid block accepted | `fail` | `accepted-invalid` |
| A valid block refused | `fail` | `rejected-valid` |
| An invalid block refused for another reason | `fail` | `wrong-exception` |
| Another last block, or another state | `fail` | `head` or `post` |
| A block that the engine can't run | `unsupported` | `unsupported` |
| No reply, or one that breaks the protocol | `error` | `missing`, `malformed` or `unattributable` |
| Another exit code, or too slow | `crash` or `timeout` | `engine-crash` or `engine-timeout` |

The first block with a wrong answer decides. `wrong-exception` comes last, so it also means that the last block and the state are right. Only `pass` counts as a pass, and everything else stays in the total. A wrong state is shown by the first account that differs, with only the fields and slots that do.

[fake.py](fake.py) is an engine that knows the answers and gets one thing wrong on purpose. `python3 -B -m unittest tests.test_block_corpus` uses it offline, without the archive.

## Limits

- The state is compared account by account, not by its root. The engine checks the root in the header itself.
- Receipts, requests and gas are only checked through the header, because the engine must compare them with it. An engine that skips such a check fails only on the tests whose invalid block needs it.
- The fixtures give the access lists as JSON, and `freeze.py` encodes them. An engine's own list is only checked through the hash in the header.
