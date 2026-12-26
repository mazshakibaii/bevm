# Block access lists of whole Amsterdam blocks (#94)

**Question.** Can a host build the EIP-7928 access list of an Amsterdam block from what BEVM reports, and do the public functions give the right result for whole blocks?

**Answer.** Yes, for every valid block in the official tests. All **28,619** valid Amsterdam blocks ran, and all **28,619** lists have the hash in the block's header.

## Results

| Check | Expected | Observed |
|---|---:|---:|
| Tests with an Amsterdam network | 27,040 | 27,040 run |
| Valid Amsterdam blocks: list hash, item limit, block gas, requests hash | 28,619 | 28,619 equal, 0 different, 0 not run |
| Valid blocks before the fork, in transition tests: gas and requests hash | 165 | 165 equal |
| Status, cumulative gas and logs of every receipt | 27,676 blocks | 27,676 equal. The other 1,108 valid blocks publish no receipts |
| State after the last block, every account and slot | 27,040 | 27,040 equal |
| The same tests without records | The same results | 27,040 the same |

**Invalid blocks.** 5,972 blocks must be refused. The 220 that are about lists, requests or system calls ran, each after the valid blocks before it, and all 220 were caught:

| Blocks | Why it must be refused | What showed it |
|---:|---|---|
| 141 | The list or its hash is wrong | The hash differs. For 27 of them the tests also accept the size limit as the reason |
| 1 | The header has no list hash | It is missing |
| 9 | The list is over the size limit | `items()` |
| 49 | The requests are wrong | The requests hash differs |
| 16 | A system contract fails | `Ran` without success |
| 4 | A system contract has no code | `NoCode` |

The other 5,752 weren't run. They break rules about headers and transactions that aren't part of this question.

**System calls.** This is the first comparison of `system_call` with official data: six calls in each Amsterdam block and four in each older one. No difference was found.

**Failures on the way.** Before the last two engine changes, 158 of the 28,619 lists differed. In 8 the delegate of a call that couldn't pay was missing. In 150 the beneficiary of a `SELFDESTRUCT` with nothing to send was missing, because the frame reverted or ran out of gas. The results were right in all of them. Each has a test now.

## Cost

Instructions for each iteration of the Osaka benchmark, counted with callgrind on this machine. No time was measured.

| Workload | Base `5c0a6b6` | With this change |
|---|---:|---:|
| `eth` | 12,124 | 12,109 |
| `transfer` | 40,473 | 40,460 |
| `swap` | 177,102 | 177,064 |
| `block` | 12,988,008 | 12,983,275 |

The counts vary by about 5 between runs of the same program. On a sample of 101 Amsterdam tests with 94 valid blocks and 123 transactions, records, the list, its hash and printing it added 9.8% to the instructions of the whole program, which also reads its input and recovers signers.

## Inputs and pins

- **Base** `5c0a6b6`, plus the commits up to the one that adds this report. **Blood** 0.0.22.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **The selected tests**, 2.0 GB and not in Git: SHA-256 `7e214c46d913860f3e1ab9ea94ed58a0caf92dfe20b1abb9768de6d8a726cea6`.
- **Expected values** come only from the archive. [counts.json](counts.json) has every count, where "plain" is a run without records.
- **Host:** Linux x86-64, four shared CPUs, Python 3.

## Replay

`replay.sh` checks the archive, selects the tests, builds [host.blood](host.blood) in a workspace of its own and runs [compare.py](compare.py). It needs `blood` on the path, 5 GB of disk and a few minutes.

```sh
bash evidence/block-access/replay.sh $S/fixtures.tar.gz NEW_DIR
```

## Limits

- The host is a test program. It takes the header as given, and checks neither its other fields, nor blob counts, nor the state root and transaction root. Accounts and slots are compared one by one instead of by root.
- It takes the base fee, the excess blob gas and the update fraction from the test.
- The prestate is always complete, so no block here asks a `StateSource`. The unit tests cover a record with one. In the review of #110, a changed host took all state from a source, and all 28,619 lists matched.
- Nothing compares with another client, and nothing here is a mainnet block.

## Next decision

Whether a block runner is worth keeping. `host.blood` is most of one, and it would let CI replay whole official blocks beside the transactions of the state tests.
