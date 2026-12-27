# Block test corpus (#118)

**Question.** Can the harness freeze every official block test from Paris to Amsterdam and score a program on them, and what does a full run cost?

**Answer.** Yes. All **83,611 tests with 103,098 blocks** are frozen by hash and count. A program that gives the right answers scores 83,611, and each wrong one gets the score worked out beforehand. A freeze takes under two minutes and 3.6 GB of disk. A scoring pass with a fake engine takes about 75 seconds. **No engine was run, and no support for blocks is claimed.**

## Contents

| Network | Tests | Blocks | Invalid blocks | Size, MiB |
|---|---:|---:|---:|---:|
| Paris | 4,383 | 5,881 | 299 | 27 |
| Paris to Shanghai | 40 | 80 | 0 | 1 |
| Shanghai | 4,628 | 6,157 | 313 | 32 |
| Shanghai to Cancun | 60 | 296 | 8 | 1 |
| Cancun | 12,875 | 14,610 | 857 | 114 |
| Cancun to Prague | 87 | 846 | 7 | 15 |
| Prague | 16,540 | 18,931 | 1,692 | 737 |
| Prague to Osaka | 66 | 132 | 9 | 69 |
| Osaka | 17,463 | 19,905 | 1,693 | 917 |
| Osaka to BPO1 | 25 | 453 | 1 | 2 |
| BPO1 | 190 | 298 | 88 | 8 |
| BPO1 to BPO2 | 24 | 455 | 1 | 3 |
| BPO2 | 190 | 298 | 88 | 8 |
| BPO2 to Amsterdam | 193 | 409 | 39 | 15 |
| Amsterdam | 26,417 | 32,821 | 5,755 | 1,432 |
| Amsterdam to a BPO increase | 26 | 456 | 1 | 3 |
| Amsterdam, BPO increase | 190 | 298 | 88 | 9 |
| Amsterdam to a BPO decrease | 24 | 474 | 1 | 3 |
| Amsterdam, BPO decrease | 190 | 298 | 88 | 9 |
| **All** | **83,611** | **103,098** | **11,028** | **3,398** |

[summary.json](summary.json) has the digests. No test was left out, and all use chain 1.

## Checks

| Check | Expected | Observed |
|---|---|---|
| Tests and blocks of each network against a count made apart from this code | 83,611 and 103,098 | The same, and the freeze refuses any other count |
| Fixture hash of each test against the release's index | 83,611 | 83,611 |
| Each valid block's parent is the last valid block, and the last one is the test's `lastblockhash` | 83,611 tests | 83,611 |
| A test with no valid block ends in the state it began with | 6,323 | 6,323 |
| Keccak of the genesis header against the fixture, with the pinned `rlp` and `pycryptodome` | 83,611 | 83,611 |
| Keccak of each valid block's header against the fixture | 92,070 | 92,070 |
| Fork and blob parameters against the time in the raw header and the test's config | 103,098 | 103,098 |
| Second freeze | Identical digests | Identical |

**Fake engines on the whole corpus.** The expected scores came from a separate extract of the archive, before the runs.

| Engine | Expected passes | Observed |
|---|---:|---:|
| The right answers | 83,611 | 83,611 |
| Accepts every block | 72,593, the tests without an invalid block | 72,593, and 11,018 `accepted-invalid` |
| Refuses every block, invalid ones for the right reason | 6,323, the tests with nothing else | 6,323, and 77,288 `rejected-valid` |
| Right, but with a wrong reason | 72,593 | 72,593, and 11,018 `wrong-exception` |

**Planted faults.** On the 193 tests of BPO2 to Amsterdam, test `3bea0381e0d0e53e` was spoiled in one way at a time: an account's balance, a slot, a reason, the last hash, `unsupported`, no reply, and a crash. Each run scored 192, named that test and exited 1. Unspoiled it scored 193 and exited 0.

**The access lists (#129).** The inputs first left out the list that comes beside an Amsterdam block. Now they have it, as RLP that `freeze.py` makes from the fixture's JSON. Only the inputs changed: every count and every digest of the answers is the same as before. A second whole freeze gave the recorded digests again.

| Check | Expected | Observed |
|---|---|---|
| Keccak of each list against the hash in its block's header, with the pinned `rlp` and `eth-hash` | All but the two tests with a wrong or missing hash | 34,567 equal, 2 differ: `test_bal_invalid_hash_mismatch` and a header without the hash |

## Time and size

Measured once each on 4 CPUs, with other jobs running (a load of 4 to 6), so the wall times are rough upper bounds.

| Step | Cost |
|---|---|
| Freeze | 102, 107 and, with the access lists, 103 s of wall time and of CPU, one process, 1.1 GB of memory |
| Score, right answers, all networks, `--jobs 4` | 75 s of wall time, 202 s of CPU, both with the fake engine's own time |
| Score, right answers, Osaka to Amsterdam with their BPO networks (44,932 tests, 56,165 blocks) | 52 s of wall time, 116 s of CPU |
| Checking the digests of all files, part of each score | 4 s |
| Disk, all networks | 3.56 GB: inputs 2.18 GB, answers 1.38 GB |
| Disk, Osaka to Amsterdam with their BPO networks | 2.5 GB |
| Compressed, all networks | 43 MB with zstd level 3 before the access lists were added, 341 MB with gzip level 1 |
| Compressed, Osaka to Amsterdam with their BPO networks | 22 MB with zstd level 3, also before |

- An engine's own time comes on top. Nothing here says how long BEVM takes.
- The files compress so well because most tests begin with the same system contracts.
- The largest test is a line of 34 million characters, and the largest block is just over 8 MiB.

## Inputs and pins

- **Base** `b9fe6b7`, plus the change that adds this report.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **Host:** Linux x86-64, Python 3.13.

## Replay

```sh
python3 -B adapters/block/freeze.py $S/fixtures.tar.gz $S/blocks
cmp $S/blocks/summary.json evidence/block-corpus/summary.json
python3 -B adapters/block/fake.py index $S/blocks index.json
python3 -B adapters/block/score.py $S/blocks --engine "python3 -B adapters/block/fake.py accept index.json" --out accept.json
```

## Limits

- The fakes prove the scorer, not an engine.
- The state root of each `postState` was not recomputed. The digests rest on the pinned archive.
- Tests before Paris, and the Engine API and sync formats, are not included.
- One machine, with other work on it.

**Next decision.** None for the owners now. The block engine (#122) needs the [protocol](../../adapters/block/README.md), and the CI ticket needs the times and sizes above.
