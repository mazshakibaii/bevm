# REVM state reference

`state-reference` runs one signed transaction per JSON line on pinned REVM v120 (`6b2e655b`, crate 43.0.3) and returns the complete resulting allocation. alloy-consensus 2.9.1 decodes the raw bytes and recovers the sender. It never sees an expected value and never opens a connection.

```sh
export CARGO_TARGET_DIR=/home/user/sprint/state-target
cargo test --locked && cargo build --release --locked
$CARGO_TARGET_DIR/release/state-reference < cases.jsonl > results.jsonl
python3 -I corpus.py $CARGO_TARGET_DIR/release/state-reference <fixtures/state_tests/for_osaka> [workers]
```

[EVM replay](../../../docs/evm-replay.md) builds it as `$S/state-target/release/state-reference`.

## Input

Every field is required. Unknown and repeated fields are errors, and so is a field that the fork doesn't have.

- `id`: string, returned unchanged.
- `fork`: an EELS name from `Frontier` to `Amsterdam`. Petersburg is `ConstantinopleFix`. The chain ID is always 1, because the input has no field for it.
- `env`: `currentCoinbase`, `currentGasLimit`, `currentNumber`, `currentTimestamp` and `currentDifficulty` (zero from Paris). From London `currentBaseFee`, from Paris `currentRandom` (32 bytes), from Cancun `currentExcessBlobGas`, and for Amsterdam `slotNumber`.
- `pre`: 20-byte address to `{nonce, balance, code, storage}`. Quantities may have leading zeros. A zero storage value means an absent slot.
- `txbytes`: signed EIP-2718 bytes, types 0 to 4. Blob transactions carry no sidecar.

## Output

One line per input line, in order. The process exits 0 unless its I/O fails, so read every `status`.

- `accepted`: `output`, `gasUsed` (after refunds and the calldata floor), `success`, `logs`, `post`. A reverted or halted transaction is accepted with `success` false. For a successful creation `output` is the deployed code. After a halt it is `0x`.
- `invalid`: REVM or the decoder rejected the transaction. REVM takes a recovered sender, so the adapter applies the fork's signature rules: a high `s` is valid in Frontier only (EIP-2), and a chain ID in the signature needs Spurious Dragon (EIP-155). `reason` is REVM's own wording. [reasons.json](reasons.json) maps the seven messages of the frozen sample to EELS names for `harness.py --reasons`. Any other message stays unclassified and fails.
- `unsupported`: another fork, non-zero difficulty from Paris, malformed `ef01` code, a value wider than the backend's integers, excess blob gas above 250,000,000 (190,000,000 in Cancun), or a `BLOCKHASH` lookup, whose history the input lacks.
- `error`: malformed input, a REVM internal error or a panic. `id` is null if it could not be read.

`post` holds untouched accounts, including empty ones. Touched empty accounts are removed from Spurious Dragon (EIP-161) and kept before it. Quantities are whole bytes without leading zero bytes, so zero is `0x00`.

## Checked result

EELS `tests@v21.0.3` (the archive in `parity/data/release.json`, SHA-256 `46bd48fb…`), all 2,192 files in `state_tests/for_osaka`, 14,664 cases:

| Result | Cases |
|---|---|
| Accepted, with equal gas, status, logs and full post-state | 13,849 |
| Invalid, where the fixture expects an exception | 814 |
| Unsupported | 1 |

The unsupported case is `test_high_gas_price_paris`: its gas price exceeds alloy's 128 bits. The fixture expects a rejection. `corpus.py` counts it and therefore exits 1. It compares allocations, not trie roots or log hashes, and checks that a rejection happened, not that its reason agrees. The stricter [corpus score](../../../evidence/osaka-corpus/report.md) also compares roots, log hashes and reasons: 14,661 pass, 2 fail, 1 unsupported.

## Limits

- REVM's collision check reads nonce and code but not storage (EIP-7610). Creating at an address that has only storage succeeds here and clears that storage. The adapter leaves this alone. The pinned EELS does the same, so a difference there is one between the EIP and both of them. See the [generated transactions](../../../evidence/engine-fuzz/report.md).
- There are no system calls, withdrawals, requests or block-level checks. One line is one transaction in isolation.
- The blob limits and fee fraction are the fork's own. The blob-parameter forks between Osaka and Amsterdam are not modelled.
- REVM v120 has no limit of 4,294,967,295 on an Amsterdam transaction's gas (EIP-8037). The [Amsterdam score](../../../evidence/amsterdam-corpus/report.md) lists the 5 cases it accepts wrongly.
- The [score of the older forks](../../../evidence/older-forks-corpus/report.md) lists the 17 cases before Osaka that do not pass. None is a wrong result from REVM.
