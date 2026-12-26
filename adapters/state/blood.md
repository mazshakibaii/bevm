# Blood transaction engine

[blood.py](blood.py) joins the transaction decoder, sender recovery from [adapters/tx](../tx/README.md) and the Blood engine into one `--engine` command. It needs the Python environment described there. [EVM replay](../../docs/evm-replay.md) prepares both environments under `$S`, which replaces `~/sprint` below, and runs all 14,664 cases with the precompile bridge.

```sh
blood build eth_tx_cli.cli.main --release -o ./tx
blood build bevm_tx.cli.main --release -o ./bevm-tx
blood build eth_trie_cli.cli.main --release -o ./eth-trie
python3 -B adapters/state/harness.py ~/sprint/osaka \
  --engine "$HOME/sprint/txenv/bin/python -B adapters/state/blood.py --decoder ./tx --engine ./bevm-tx" \
  --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py" --check-roots ./eth-trie --out results.jsonl
```

- The decoder sees `txbytes` and `fork` only. The engine sees `id`, `fork`, `env`, `pre` and an explicit `tx` with the recovered sender. For types 0 and 1 the gas price fills both fee fields.
- Type 3 adds `maxFeePerBlobGas` and `blobVersionedHashes`. Type 4 adds `authorizationList`, whose entries hold `chainId`, `address`, `nonce` and `authority`. The engine requires these fields for their type and refuses them for any other.
- `authority` is the signer that `oracle.recover_authority` finds, or `0x` if the signature names none. Execution skips such a tuple and still charges for it. The signature itself is not sent.
- Frontier accepts an `s` over half the group order, which the oracle refuses. The driver then recovers the sender from the other signature of the same message, with n - s and the other parity.
- CALL, CALLCODE, DELEGATECALL and STATICCALL run and follow one EIP-7702 delegation. Creation transactions, CREATE, CREATE2 and SELFDESTRUCT run too. Calls to precompiles are `unsupported` unless `--engine` is the [native bridge](../../docs/precompiles.md).
- Decoder refusals and bad signatures are `invalid`. A transaction that only breaks a rule still goes to the engine, so that the reason is the fault that EELS names first. If its chain or signature is wrong, the engine gets the zero address as sender, and its answer counts only for what EELS checks before the chain. On Amsterdam the chain and the signature come first, so the engine isn't asked. The type 3 network wrapper and names that are not a fork from Frontier to Amsterdam, such as `BPO1`, are `unsupported`. Decoded fields that differ from the bytes, or have a wrong width, are `error`.
- Unknown input fields, a crash, a timeout, or a missing, extra or reordered reply exit 2 with no output. The [harness](README.md) scores that as `crash` for every case.
- `--timeout` (25 s) applies to each program. Keep twice that under the harness timeout.
- The decoder's replies carry no id. A swap of two decoded replies is an `error`, because they are checked against the bytes. A swap of two refusals would not be noticed.

`TX_DECODE=./tx python3 -B -m unittest tests.test_state_blood` runs offline with stand-in programs, plus one check with the real decoder.

`TX_DECODE=./tx BEVM_TX=./bevm-tx python3 -B -m unittest tests.test_state_exec` runs signed transactions through the real programs. `tests.test_typed_execution` does the same for types 3 and 4. Set `STATE_REFERENCE` to the [REVM reference](revm/README.md) and `OSAKA_CASES` to the extracted sample to compare complete replies, including output. See the [evidence](../../evidence/execution/report.md).
