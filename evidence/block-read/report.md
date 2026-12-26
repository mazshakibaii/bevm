# Reading blocks and checking their headers (#119, #120)

26 December 2026 · Blood 0.0.22

**Question.** Do `read_block` and `check_header` in [`core/bevm_block`](../../core/bevm_block) agree with every official block test from Paris to Amsterdam?

**Answer.** Yes. All **103,098 blocks** get an answer that their test allows. No block was run, so this doesn't show that BEVM refuses every invalid block.

| Blocks | Count |
|---|---:|
| Valid, accepted, with the right hash | 92,070 of 92,070 |
| Invalid, refused for a reason that the test allows | 5,161 |
| Invalid, not refused here and left to the run of the block | 5,867 |
| Refused for another reason, or wrongly accepted or refused | 0 |

## Expected results

They come from the tests' own answers in the [frozen corpus](../block-corpus/report.md).

- The hash of a valid block is the one that the next valid block names as its parent, or the test's last hash.
- A block whose test allows `INCORRECT_EXCESS_BLOB_GAS`, `INVALID_GASLIMIT`, `INVALID_BASEFEE_PER_GAS`, `INVALID_GAS_USED_ABOVE_LIMIT` or `RLP_BLOCK_LIMIT_EXCEEDED` must be refused here.

| Refused as | Blocks |
|---|---:|
| `INCORRECT_EXCESS_BLOB_GAS` | 5,113 |
| `INVALID_GASLIMIT` | 17 |
| `RLP_STRUCTURES_ENCODING` | 12 |
| `INCORRECT_BLOCK_FORMAT` | 8 |
| `INVALID_BASEFEE_PER_GAS` | 6 |
| `RLP_BLOCK_LIMIT_EXCEEDED` | 3 |
| `INVALID_BAL_HASH`, `INVALID_BLOCK_HASH` | 1 each |

## Left to the run

Most need a transaction, a system call or a result. These could look as if they belonged here:

| Allowed reason | Blocks | Why it isn't refused here |
|---|---:|---|
| `BLOB_GAS_USED_ABOVE_LIMIT` or `INCORRECT_BLOB_GAS_USED` | 49 | EELS has no header rule for the limit. It compares the header with the blob gas of the transactions, which can't pass the limit |
| `RLP_STRUCTURES_ENCODING` or `TYPE_3_TX_CONTRACT_CREATION` | 4 | The fault is inside a transaction. `eth_tx` refuses it with the second name |
| `INCORRECT_BLOCK_FORMAT` | 2 | The fault is in an access list that came beside the block. The block has only its hash |

## Replay

`compare.py` checks the corpus against [its digests](../block-corpus/summary.json) first. The run takes under a minute.

```sh
python3 -B adapters/block/freeze.py ~/sprint/fixtures.tar.gz ~/sprint/blocks
bash evidence/block-read/replay.sh ~/sprint/blocks NEW_DIR
```

## Limits

- Transactions and withdrawals are compared through their roots in [block-roots](../block-roots/report.md), not here.
- Damaged bytes have unit tests only.
- No official block has a legacy transaction inside a byte string. EELS refuses that from Paris to Osaka and accepts it on Amsterdam, and Geth 1.17.12 refuses it on every fork. `read_block` refuses it up to Osaka and says `unsupported` on Amsterdam. That is a unit test.
- The parent is taken to be valid, as `check_header` says.

## Next decision

None. [#122](https://github.com/mazshakibaii/bevm/issues/122) runs the blocks that are left.
