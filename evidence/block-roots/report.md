# Roots, logs bloom and requests hash of a block (#121)

26 December 2026 · Blood 0.0.22

**Question.** Do the functions in [roots.blood](../../core/bevm_block/roots.blood) give what the official headers and state tests say?

**Answer.** Yes, wherever the archive publishes the input: no value differs.

## Blocks

All 92,070 valid blocks from Paris to Amsterdam, compared with their own headers. The 11,028 blocks that must be refused are left out.

| Field | Equal | Different | Not compared |
|---|---:|---:|---|
| Transactions root | 92,070 | 0 | |
| Withdrawals root | 86,448 | 0 | 5,622 blocks before Shanghai, which have none |
| Receipts root and logs bloom | 92,060 | 0 | 10 blocks whose receipts the archive doesn't publish |
| Requests hash | 66,109 | 0 | 25,961 blocks before Prague, which have none |

Many of these blocks have an empty list. 88,802 have a receipt, 15,485 a log, 606 a withdrawal and 1,362 a request.

## States

BEVM ran each state test, and `state_root` hashed the `State` that was left.

| Transactions | Osaka, root equal | Amsterdam, root equal |
|---|---:|---:|
| Accepted | 13,849 of 13,849 | 15,872 of 15,872 |
| Refused by the engine | 813 of 813 | 1,002 of 1,002 |
| Refused by the decoder | 2 of 2 | 33 of 33 |
| All | 14,664 of 14,664 | 16,907 of 16,907 |

When the decoder refuses a transaction, the engine never has its state. The host loads it from the test instead. The harness also passed every case of both corpora with these programs.

## Inputs

- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **Transactions and withdrawals** are the bytes in each block's `rlp`. **Receipts** are the published fields, encoded again. The published bytes of a receipt aren't used.
- **Requests** come from the Engine API form of the same tests, matched by block hash.
- **State tests** are the [Osaka](../osaka-corpus/report.md) and [Amsterdam](../amsterdam-corpus/report.md) corpora.

## Failures on the way

- The first run showed 3 different requests hashes. Some payloads that must be refused carry other requests under the hash of a valid block, and the script had used those. It now skips payloads that the archive marks with `validationError`.
- The second run had no root for 2 Osaka cases that the decoder refuses. The host now loads those states.

## Replay

Prepare `$S` as in [EVM replay](../../docs/evm-replay.md) and source `$S/env`. The run needs a new directory and takes a few minutes.

```sh
bash evidence/block-roots/replay.sh NEW_DIR
```

## Limits

- An empty account (EIP-161) is left out of the root. No state in the archive's block tests since Paris or in the two corpora has one, so only a unit test covers it.
- A state with storage at an address without an account gives no root. No case of the corpora has that either.
- Every state here holds all of its accounts. That a state loaded on demand gives no root is a unit test.
- The trie is rebuilt each time. Nothing was timed.

## Next decision

None. [#122](https://github.com/mazshakibaii/bevm/issues/122) runs a block and compares these values with its header.
