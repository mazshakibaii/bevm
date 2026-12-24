# S06 | Failure matrix

24 December 2026. Observed on REVM 43.0.3 (Osaka) and repeated on py-evm 0.12.1b1 (Prague). Names in the first column are scenarios in [traces.json](traces.json). Each starts from Bea (0 units, 100,000 pence) and Sam (100, 0). "Unchanged" covers both assets, allowances, head, sequence and the instruction record. Every executed transaction advanced the writer's nonce by one and charged gas × price 10, of which 3 went to the beneficiary and 7 was burned.

| Scenario | Contract result | Economic effect and logs | Gas | Toy model |
|---|---|---|---:|---|
| success | success, `Settled`, sequence 1 | Bea (100, 0), Sam (0, 100,000). Transfer, Transfer, Settled | 200,123 | committed, same balances |
| cash-frozen | revert `Frozen(Bea)` after the TEST leg returned | Unchanged, no receipt log. The trace holds the undone Transfer | 183,894 | aborted by an injected fault. No freeze or trace |
| cash-short (1,001p) | revert `InsufficientBalance(Bea, 100000, 100100)` after the TEST leg | Unchanged, no log | 188,369 | aborted |
| revert-then-retry | revert, then the **same ID settles** once unfrozen | Success balances | 183,894 + 200,123 | same. An abort is not recorded |
| attempt-frozen | success, `Rejected` with reason. Later retries return `Rejected` | Assets unchanged, record written. Rejected, then Replayed | 299,977, then 35,788 or 32,398 | cannot express |
| attempt-expired, -revoked, -short, -allowance, -fill-reused, compete-attempt | success, `Rejected` with the matching reason | Assets unchanged by the attempt, record written | 151,947–349,387 | cannot express |
| tick-19 / tick-20 | settled / revert `Expired(20, 20)` | Success / unchanged | 200,123 / 30,229 | committed / unauthorised |
| revoked | revert `NotGranted(Sam)` | Unchanged | 35,940 | unauthorised through one global flag |
| duplicate, tick 25 | success, saved `Settled`, sequence 1 | Unchanged, one Replayed log, no asset called | 32,398 | duplicate, free |
| changed-terms (900p, same ID) | revert `IdConflict(I1)` through both entry points | Unchanged, first record kept | 29,974 | id-conflict |
| fill-reused (new ID, funds replenished) | revert `FillAlreadySettled(F1, I1)` | Unchanged | 38,510 | **accepts**. It has no fill ID |
| compete-a-first / compete-b-first | first settles, second reverts `StaleParent` | One success, loser unchanged | 200,123, then 30,296 | stale |
| compete-refreshed (new parent) | revert `InsufficientBalance(Sam, 0, 100)` | Unchanged | 128,406 | invalid |
| unreserved-spend | revert `InsufficientBalance(Sam, 60, 100)` | Sam's earlier transfer of 40 to Kim stands, no DvP leg | 145,146 | cannot express |
| lost-ack, query | record reads `None` before and `Settled` after | None | 0 | reply-lost, then duplicate |
| lost-ack, same nonce | **not executed**, `NonceTooLow` | None. No receipt, fee or nonce change | 0 | cannot express |
| lost-ack, new nonce | success, saved `Settled` | Unchanged, Replayed | 32,398 | duplicate |
| zero-id, zero fill | revert `ZeroId` before any lookup | Unchanged | 28,520 | **accepts** an empty key |
| attempt-overflow | revert `Panic(0x11)` propagated | Unchanged, ID unused | 41,516 | cannot express. Python integers |
| attempt-mute (asset returns false) | revert with empty returndata propagated | Unchanged, ID unused | 179,276 | cannot express |
| attempt-starved (120,000 limit) | inner out of gas, outer revert with empty returndata. A funded retry settles | Unchanged, then success | 118,751, then 203,399 | cannot express |
| halt (40,000 limit) | exceptional halt, whole limit consumed | Unchanged | 40,000 | cannot express |
| malformed, not-writer | revert with a named reason | Unchanged | 28,520–33,753 | partly, as unauthorised or invalid |

## Differences from the toy model

- Balances and the committed height agree in the 11 mapped cases. This is a comparison of selected cases. The toy's 10,000 traces were not replayed through the contract.
- The toy compares a height. The contract compares a hash of parent, ID, terms and sequence, so it distinguishes two different successors at the same height.
- The toy looks up the ID before the domain. The contract checks the domain first, so a foreign message never reads a local record. Its full order is domain, zero ID, saved record, parent, expiry, policy, asset, amount, grants, fill, delivery, payment.
- The toy has one `allowed` flag. The contract holds a revocable grant per party for one exact terms hash.
- The toy allows a fill to be split over several IDs. The contract settles a fill once, in full.
- The toy returns a status for free. The contract has five outcomes to reconcile: not executed, success, recorded rejection, revert and halt.

## Remaining requirements

| Requirement from [S01](../S01/trade.md) | State | Where it goes |
|---|---|---|
| Atomic two-leg commit, ID and terms, parent, expiry, revocation, saved disposition | Observed here | D02 repeats with real policy |
| Recorded, terminal rejection | Observed through `attempt()` for all seven allowlisted reasons | D02 |
| Reservation, available balance, hold release | **Not built.** unreserved-spend shows an allowance does not provide it | D02. Expected to be ordinary contract state, unproven here |
| Corrections, linked entries, delegated or signed grants, participant nonces | Not built | D01, D02 |
| Writer epoch, fencing, crash restore, outbox, independent replay | Outside the contract, not tested | S07, F track |
| Lab-final verifier | Not built. A receipt here is an execution result, not finality | G6 |
| Role-by-field disclosure | Not met. Logs, calldata and storage expose every trade field to anyone with node access | D01, G6 |
