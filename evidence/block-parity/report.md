# Whole blocks against the official tests (#122, #123, #129)

**Question.** Does BEVM give the right answer for every official block test from Paris to Amsterdam, and does CI notice when it stops?

**Answer.** BEVM passes **all 83,611** tests, which hold 103,098 blocks. CI runs them on each change to the engine and fails if one doesn't pass. A few header rules have no official test. The Blood tests cover those.

This is a result on frozen synthetic blocks. It is not a claim about mainnet, speed or readiness.

## Results

| Networks | Tests | Pass | Fail |
|---|---:|---:|---:|
| Paris, and Paris to Shanghai | 4,423 | 4,423 | 0 |
| Shanghai, and Shanghai to Cancun | 4,688 | 4,688 | 0 |
| Cancun, and Cancun to Prague | 12,962 | 12,962 | 0 |
| Prague, and Prague to Osaka | 16,606 | 16,606 | 0 |
| Osaka, and Osaka to BPO1 | 17,488 | 17,488 | 0 |
| BPO1, BPO2 and the change between them | 404 | 404 | 0 |
| Amsterdam, and BPO2 to Amsterdam | 26,610 | 26,610 | 0 |
| Amsterdam with other blob limits | 430 | 430 | 0 |
| **All** | **83,611** | **83,611** | **0** |

None is `unsupported`, missing or a crash. A pass means that each valid block was accepted, each invalid one was refused for a reason that the test allows, and the last block and the final state are right. [The scorer's guide](../../adapters/block/README.md) has the rules.

## The three that failed at first

Until #129 BEVM passed 83,608. The other three are in `tests/amsterdam/eip7928_block_level_access_lists/test_block_access_lists_invalid.py`. BEVM refused each block, as it must, but answered `INVALID_BLOCK_ACCESS_LIST`.

| Id | Test | Expected |
|---|---|---|
| `1760aca303419f0a` | `test_bal_invalid_account_order` | `INCORRECT_BLOCK_FORMAT` |
| `5d7706e0dde7fd03` | `test_bal_invalid_duplicate_account` | `INCORRECT_BLOCK_FORMAT` |
| `19f1dcccfa61ac2d` | `test_bal_invalid_hash_mismatch` | `INVALID_BAL_HASH` or `INVALID_BLOCK_HASH` |

In each, the access list hash in the header doesn't fit the block. The expected name says what is wrong with the list, which came beside the block. The block has only the hash, `run_block` didn't take the list, and the frozen inputs left it out.

Now the inputs have the list of every block that came with one, valid or not, and `run_block` takes it as an option. The list only chooses the name. It can't make a block valid or invalid. [ADR 0017](../../docs/adr/0017-whole-blocks.md) has the rule. The scorer and the expected answers didn't change.

**The first rule was too simple.** It called any list with accounts out of order a wrong form. The three then passed, but `test_bal_invalid_account` failed, because its list has an account too many and out of order, and the test calls that a wrong list. The final rule looks at the accounts first.

## Does CI notice?

Each fault was planted alone in a copy of the checkout. The changed engine then ran all 83,611 tests, and its report went through the check that CI used then. That was before #129, so 83,608 was the most that could pass.

| Planted | Tests that pass | Check |
|---|---:|---|
| Nothing | 83,608 | Green |
| Receipts root: a failed transaction counts as successful | 74,008 | Red |
| State root: slots that were set to zero stay in it | 11,240 | Red |
| Gas used: Amsterdam's state gas is left out of the total | 69,581 | Red |
| Refusal: a wrong excess blob gas is accepted | 78,495 | Red |
| Refusal: a wrong requests hash is accepted | 83,473 | Red |
| Known failure: BEVM gives another name for a wrong access list hash | 83,470 | Red |
| One test without a reply | 83,607 | Red |
| Only Osaka and Amsterdam are run | 43,877 of 43,880 | Red |
| Refusal: a wrong state root is accepted | 83,608 | **Green** |
| Refusal: a block older than its parent is accepted | 83,608 | **Green** |
| Refusal: the gas limit may move by any amount | 83,608 | **Green** |

**The last three are a gap in the official tests.** No official block breaks only one of these rules. Among the names of the rules that `run_block` checks itself, the tests never expect these 15:

- `INVALID_STATE_ROOT`, `INVALID_RECEIPTS_ROOT`, `INVALID_TRANSACTIONS_ROOT`, `INVALID_LOG_BLOOM`
- `UNKNOWN_PARENT`, `INVALID_BLOCK_NUMBER`, `INVALID_BLOCK_TIMESTAMP_OLDER_THAN_PARENT`, `INVALID_GAS_USED_ABOVE_LIMIT`, `EXTRA_DATA_TOO_BIG`
- `IMPORT_IMPOSSIBLE_DIFFICULTY_OVER_PARIS`, `IMPORT_IMPOSSIBLE_PARIS_WRONG_POW`, `IMPORT_IMPOSSIBLE_UNCLES_OVER_PARIS`
- `NONCE_OVERFLOW`, `GASLIMIT_OVERFLOW`, `GASPRICE_OVERFLOW`

The transaction decoder has more names that no block test expects, such as `TYPE_NOT_SUPPORTED` and `RLP_TOO_FEW_ELEMENTS`. They were not counted here, and the [decoding cases](../../core/eth_tx/decode_tests.blood) cover them.

The check for each of the 15 was taken out in turn, and `blood test` ran. CI runs that too, in `native (engine)`. It fails for all of them, and for the gas limit. The last two had no test at first, so one was added.

## Expected and observed

| Check | Expected | Observed |
|---|---|---|
| Tests and blocks against the [frozen corpus](../block-corpus/report.md) | 83,611 and 103,098 | The same |
| Tests frozen again by `standalone.sh` from the fixture archive | The recorded digests | Identical |
| `standalone.sh` with the tests there already, and without | Green | Green both times, with the same program |

## Cost in CI

The tests run in `native (standalone)`, beside `native (engine)`. Both jobs on GitHub, for the last commit without the tests and the first with them:

| | Without | With |
|---|---:|---:|
| `native (standalone)`, whole job | 7 min | 13.9 min |
| Its script | 6.4 min | 13.3 min |
| `native (engine)`, whole job | 11 min | 11.8 min |

About 4 of the added minutes were downloading and preparing the test data, because the kept copy didn't fit this change. Later runs can reuse it. A run took 14 minutes in all, within the usual 10 to 16.

## Inputs and environment

- **After #129** BEVM is the commit that adds this line, with program SHA-256 `bf782d7aa465eb01da4f53dca05630c4a821db063520e141b739a68b062be821`. The tests were frozen and scored in two parts, 27,040 on the six networks with Amsterdam and 56,571 on the others. The `summary.json` of the corpus is now `27da8126f26a91b784fe0b66060dfdde94e6ad63aa68380fa97a462c393c91c1`.
- **Before that,** BEVM at `eb367a6`, Blood 0.0.22. Program SHA-256 `735706147c6cd3c20cff59ca9f6d0af4b4b73b8526536271fe852e74f3cdfb89`. The planted faults ran on an earlier commit of the same branch.
- **Tests** from EELS `tests@v21.0.3`, as [block-corpus](../block-corpus/report.md) froze them. SHA-256 of its `summary.json`: `b5b7aeeb6ab4f32059bb871cce2b4ecc7845c229fd6b3aa39d469fdf8a8e23d2`.
- **Host:** Linux x86-64, 4 CPUs, 16 GB, Python 3.13.

## Reproduce

```bash
S=/tmp/bevm-env                     # absolute and outside the checkout
bash tools/evm/prepare.sh "$S"
bash tools/release/standalone.sh OUTDIR --prepared "$S"
```

The report of the tests is `OUTDIR/tests/blocks.json`. To score a program alone, from a shell with `$S/env`:

```bash
blood build bevm_block_cli.main --release -o engine
python3 adapters/block/score.py "$S/blocks" --engine ./engine --jobs 4 --out blocks.json
```

It exits 0 if every test passes.

## Limits

- Only the plain `blockchain_test` format, from Paris on. The engine, reorg and sync formats aren't covered.
- The state is complete in every test. A state on demand, where the caller has to compare the root, has Blood tests only.
- The state root is computed from the whole state for each block. No time for a block is published here.
- The test network's fork schedule and blob limits come with each test. `run_block` leaves both to the caller, so a wrong schedule in a host would not show here.
- BEVM doesn't check blob proofs.
- Every block here is for chain 1. A Blood test covers that the chain id reaches the transactions.
- On Amsterdam, a legacy transaction inside a byte string is `unsupported`, because EELS and Geth disagree about it. No official test has one.

## Next decision

None. The owner first accepted the three as known failures, and then asked for a full pass on 27 December 2026.
