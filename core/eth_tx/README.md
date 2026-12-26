# eth_tx

Decode Ethereum transaction bytes, legacy and types 1 to 4. No hashing, sender recovery or intrinsic gas. The library needs no `--caps` to install. Its command is a package of its own, [core/eth_tx_cli](../eth_tx_cli/cli.blood).

    blood build eth_tx_cli.cli.main --release -o /tmp/tx
    /tmp/tx < transactions.jsonl

Each input line is `{"txbytes":"0x..."}`, also with a `"fork"` such as `"Berlin"` if its rules should decide. Other fields and names are refused. Each gives one output line:

- `{"status":"decoded","type":0,...}` with `nonce`, `gasLimit`, `to`, `value`, `data`, `v`, `r`, `s` as raw hex. Zero and an empty `to` are `0x`. Typed transactions put the y parity in `v`.
- `{"status":"invalid","error":"TransactionException.NAME"}`
- `{"status":"unsupported","reason":"..."}` for a malformed input line or a type 3 network wrapper with blobs. This is not an Ethereum rejection.

Input that is not UTF-8 exits 2 with no output lines.

| Type | Extra fields |
|---|---|
| 0 | `gasPrice` |
| 1 | `gasPrice`, `chainId`, `accessList` (`address`, `storageKeys`) |
| 2 | `chainId`, `maxPriorityFeePerGas`, `maxFeePerGas`, `accessList` |
| 3 | type 2 fields, `maxFeePerBlobGas`, `blobVersionedHashes` |
| 4 | type 2 fields, `authorizationList` (`chainId`, `address`, `nonce`, `yParity`, `r`, `s`) |

## Rules

Fields are read in order and the first fault wins. Signature and chain checks follow once the shape is complete, for typed transactions the chain first. Every length is compared with the space left in its parent. Nesting depth is fixed, so nothing recurses on input.

- **Envelope** `RLP_ERROR_EOF`, `RLP_ERROR_SIZE` (bytes after the list), `RLP_ERROR_SIZE_LEADING_ZEROS` (any header that is not canonical), `RLP_INVALID_HEADER`, `TYPE_NOT_SUPPORTED`, `RLP_TOO_FEW_ELEMENTS`, `RLP_TOO_MANY_ELEMENTS`.
- **Fields** `RLP_INVALID_{NONCE,GASLIMIT,TO,VALUE,DATA,SIGNATURE_R,SIGNATURE_S}`, `RLP_LEADING_ZEROS_{NONCE,GASPRICE,GASLIMIT,VALUE,V,R,S}`, `RLP_LEADING_ZEROS_{NONCE,DATA}_SIZE`, `NONCE_OVERFLOW`, `NONCE_IS_MAX`, `GASLIMIT_OVERFLOW`, `GASPRICE_OVERFLOW`, `VALUE_OVERFLOW`, `ADDRESS_TOO_SHORT`, `ADDRESS_TOO_LONG`.
- **Signature** `INVALID_SIGNATURE_VRS` for a bad v or parity, r outside 1 to n-1, or s outside 1 to n/2. `INVALID_CHAINID` for any chain other than the expected one, and for a malformed chain ID. A legacy v of 27 or 28 names no chain and holds on every one.
- **Access list** `RLP_INVALID_ACCESS_LIST_{ADDRESS,STORAGE}_TOO_{SHORT,LONG}`.
- **Type 3** `TYPE_3_TX_ZERO_BLOBS`, `TYPE_3_TX_CONTRACT_CREATION`, `TYPE_3_TX_INVALID_BLOB_VERSIONED_HASH`.
- **Type 4** `TYPE_4_EMPTY_AUTHORIZATION_LIST` (after the chain and signature checks, but without sender recovery), `TYPE_4_TX_CONTRACT_CREATION`. `TYPE_4_INVALID_AUTHORIZATION_FORMAT` covers every tuple shape fault. `TYPE_4_INVALID_AUTHORITY_SIGNATURE` means only that parity is over one byte or r or s is over 32. Smaller bad signature values decode, because execution skips that tuple.

## Older forks

`eth_tx.decode_with(raw, chain_id, rules)` takes what a fork allows. `decode` and `decode_on` use `eth_tx.LATEST`, which holds since Prague.

| Rule | Changes |
|---|---|
| `newest_type` | 0 before Berlin, then 1, 2 from London, 3 from Cancun and 4 from Prague. A later type is `TYPE_n_TX_PRE_FORK`, whatever its fields hold |
| `names_chain` | False before Spurious Dragon. A legacy `v` other than 27 or 28 is then `INVALID_SIGNATURE_VRS` |
| `high_s` | True on Frontier only, where `s` goes up to n-1 |

## Deviations and limits

- A type 4 envelope that is cut short or has trailing bytes reports `TYPE_4_INVALID_AUTHORIZATION_FORMAT`, though its tuples are intact. The pinned fixtures assign that name. Other types report `RLP_ERROR_EOF` or `RLP_ERROR_SIZE`.
- `eth_tx.decode_on(raw, chain_id)` takes any 64-bit chain. `eth_tx.decode` and the command use chain 1, because the input line carries no chain. The chain in an authorization is not checked here. Execution skips a tuple for another chain.
- The 94 `transaction_test` fixtures hold no type 1 to 3 transactions and no accepted type 4 transaction. The [state corpus](../../evidence/sprint/report.md) also sends signed transactions through this decoder, including [types 3 and 4](../../evidence/typed-execution/report.md).
- Error names absent from those 94 fixtures were written from memory of the upstream list. Check them before scoring a wider selection: `NONCE_IS_MAX`, `GASLIMIT_OVERFLOW`, `GASPRICE_OVERFLOW`, the access list names, the type 3 names and `TYPE_4_TX_CONTRACT_CREATION`.
- A list where a gas price, fee or v belongs reports `RLP_INVALID_HEADER`, for want of a known specific name.
- Intrinsic gas, the Osaka gas cap, fee ordering, init code size and blob count are not checked here.
