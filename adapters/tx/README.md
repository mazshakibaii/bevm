# Transaction oracle

`oracle.py` judges a transaction decoder on the 94 frozen Osaka `transaction_test` rows. It sends the decoder only `{"txbytes": "0x..."}`, one process per row. It recovers senders and hashes with pinned libraries after a successful decode, then scores through `tools/repro/gate.py`.

```bash
uv venv ~/sprint/txenv && uv pip install --python ~/sprint/txenv/bin/python -r adapters/tx/requirements.txt
blood build eth_tx_cli.cli.main --release -o /tmp/tx
~/sprint/txenv/bin/python adapters/tx/oracle.py score --results /tmp/tx-results.jsonl -- /tmp/tx
TX_DECODE=/tmp/tx python3 -m unittest tests/test_tx.py
```

This list pins versions only, for development. The replay installs [hashed wheels](../../tools/evm/txenv.txt) of the same versions.

Set `TX_PYTHON` if the environment lives elsewhere, such as `$S/txenv/bin/python` from [EVM replay](../../docs/evm-replay.md). Without the libraries the tests skip, which is not a pass.

- `seen.stage` in the results says whether the decoder or this adapter rejected a row. The adapter checks chain ID, signature values and EIP-7702 authority bounds (`parity < 2**8`, `r` and `s < 2**256`). Tuple shape and integer encoding belong to the decoder.
- Omitted, extra or malformed responses are `error`. Crashes, timeouts and unsupported inputs keep their own status. None counts as a rejection.
- A decoded response must agree with the bytes as split by the `rlp` library. Legacy signing messages use the decoder's fields, typed ones the original encoded items. Every field of the type is required, including fees, `chainId` and lists, in the shape `core/eth_tx/README.md` gives. A missing or non-hex `nonce`, `gasLimit`, `to`, `value`, `data`, `v`, `r`, `s` or type 0 and 1 `gasPrice` fails the interface check first, as `error`. Any other missing field, and any field that differs from the bytes, is `disagree`.
- Gas is intrinsic gas without the EIP-7623 floor. The adapter does not check it against `gasLimit`. Rejected fixture rows carry a `0x00` placeholder, which is not compared.
- The frozen rows contain one valid transaction. `make_vectors.py` adds six, signed by libsecp256k1 with public toy keys. The tests also use the EIP-155 example.
