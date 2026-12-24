# Trust matrix

24 December 2026. **Desk analysis** throughout, except cells marked *model*, a toy with a stub proof ([results](results.json)). Product examples describe published documentation. No deployment was inspected. Bracketed IDs resolve to dated links in [sources.json](sources.json).

## Who decides, who can break it, how it recovers

| | Fenced writer | Existing Ethereum | Validity rollup | Validium | Consortium BFT | Canton/Daml |
|---|---|---|---|---|---|---|
| Orders | Writer holding the current epoch | Block proposers, then fork choice [ETH-FC] | Rollup sequencer proposes, Ethereum orders batches | Same as rollup | Rotating proposer and validator votes [COMET] | Synchronizer's sequencers [CANTON-FLOW] |
| Rule that stops the second commit | Atomic parent and next-index check in the log | Contract balance or parent check on one canonical chain | Settlement contract compares prior root and index | Same as rollup | One block per height, then the application's parent check | An honest signatory participant for a contested holding rejects the later request in sequence order [CANTON-CONSENSUS] |
| Assumption that breaks it | Operator or storage lies | At least 1/3 of stake equivocates [ETH-POS] | Ethereum's, plus verifier or upgrade-key failure | Same as rollup | At least 1/3 of power is faulty [COMET-FORK] | Every confirmer for the contested holdings lies, or the synchronizer equivocates |
| Lost sequencer or quorum | Stall, restore log, raise epoch | Another proposer continues. Below 2/3 finality stalls [ETH-GASPER] | Stall or L1 queue [ZK-PRIORITY]. An exit needs a deployed escape path | Stall, or freeze and exit after a grace period [STARKEX-FORCED] | Another proposer continues. Below quorum stalls | Stall, then Lab Operations restores the sequencer and mediator from their own durable store ([steps](#losing-the-dedicated-synchronizer)). A decentralised orderer would tolerate under 1/3 faulty [CANTON-BFT] |
| Withheld data | Fatal without an off-host log | Other full nodes serve it | Contract refuses a batch without data. Blobs are served about 18 days, so keep an archive [ETH-FULU] | Final state can become unrecoverable if every holder withholds [ETH-VALIDIUM] | Honest validators serve it | Each participant holds only its own view. Withheld confirmation gives a timeout verdict [CANTON-TIMEOUT]. Withheld sequencer history fails closed: no new finals until it is restored |
| Restore | Snapshot and log replay | Resync, replay from finalised checkpoint | Replay published data to the accepted root | Replay a committee copy to the accepted root | Peer sync and replay | Participant: backup under 30 days old, then replay from the sequencer [CANTON-RESTORE]. Synchronizer: synchronously replicated database [CANTON-NODE-RESTORE] |
| TEST register, issuance and correction | Test registrar on the lab securities book | Test registrar as token admin | Registrar as admin on L2, or L1 with a bridge | Same as rollup | Registrar as application role | Registrar as signatory of the holding |
| GBP-test register, issuance and correction | Test cash issuer on the lab pence book | Test cash issuer as token admin | Issuer as admin on L2, or L1 with a bridge | Same as rollup | Issuer as application role | Cash issuer as signatory of the holding |
| Commits both legs together | Yes, one log entry | Yes, one contract call | Yes if both assets live on the rollup | Same as rollup | Yes, one application transaction | Yes if both holdings are on one synchronizer |

## Who can read each field

Baseline is each route without added encryption. S01 allows the auditor, Lab Operations and Reconciliation to read both books. Real-world identity stays off every ledger with the identity officer.

| Field | S01 allows | Fenced writer | Existing Ethereum | Validity rollup | Validium | Consortium BFT | Canton/Daml |
|---|---|---|---|---|---|---|---|
| IDs, order, status | Parties, venue | As S01 | Everyone | Everyone, by data or batch | Operator, prover, committee | Every validator | Stakeholders. Sequencer sees recipients and timing, mediator sees party IDs and verdicts |
| Units and TEST balances | Own party, registrar | As S01 | Everyone | Everyone | Operator, prover, committee | Every validator | TEST-leg stakeholders |
| Price, pence and GBP balances | Own party, cash issuer | As S01 | Everyone | Everyone | Operator, prover, committee | Every validator | Cash-leg stakeholders |
| Terms (units and price together) | Parties, venue | As S01 | Everyone | Everyone | Operator, prover, committee | Every validator | Parties, plus venue as observer |
| Grants and policy inputs | Issuer of that leg | As S01 | Everyone if on chain | Prover, more if published | Operator, prover, committee | Every validator | Signatories and declared observers |
| Outsiders learn | Nothing | Nothing | All of the above | All of the above | Roots, batch timing and size | Nothing if access is closed | Nothing, if Lab Operations runs the synchronizer and S01 clears it for the metadata above. Any other operator is an outsider who sees that metadata |

Validity proofs hide nothing by themselves. Encrypting published rollup data would hide fields but makes key custody part of recovery. In Canton a party who sees an action sees its consequences [CANTON-PRIVACY], so leg separation depends on the Daml model and must be tested.

### Proposed Canton roles, both legs

Lab Operations is the **proposed** operator of the dedicated synchronizer's sequencer and mediator. S01 already lets it read both books, but does not mention party relationships, recipients, timing or message sizes. **Condition:** Privacy must clear that metadata in S01 first. A single operator also orders everything, so it can stall the route.

| Party | Participant host (proposed) | TEST leg | GBP-test leg |
|---|---|---|---|
| Sam, seller | Own node | Signatory of the units, confirms | Receives the pence |
| Bea, buyer | Own node | Receives the units | Signatory of the pence, confirms |
| TEST registrar | Own node | Signatory, confirms. Issues, freezes and corrects | No view |
| Cash issuer | Own node | No view | Signatory, confirms. Issues, freezes and corrects |
| Venue | Own node | Observer of terms and status, no balances | Same |
| Reconciliation | Own node | Observer, replays | Observer, replays |
| Restricted auditor | Own read-only node | Observer, never confirms | Observer, never confirms |
| Lab Operations, as reader | Own read-only node, separate from the synchronizer | Observer, never confirms | Observer, never confirms |

The venue must not host Bea or Sam, because a host reads its parties' balances. Running the synchronizer gives Lab Operations metadata only, so its S01 right to read both books needs the separate observer role. Each observer adds a recipient and therefore bytes, which the drill must count.

### How the auditor and Lab Operations read both books

S01 gives both of them the books and replay data. Neither role may write, confirm or vote through this access.

| Route | Restricted auditor | Lab Operations |
|---|---|---|
| Fenced writer | Permissioned read-only replica of both books and the log | Runs the writer and books, and reads through its own permissioned replica |
| Existing Ethereum | Own full node. Data is public | Own full node |
| Validity rollup | Own replica rebuilt from published data | Same, plus an archive |
| Validium | Permissioned replica fed by the operator or committee | Permissioned replica, or a committee seat |
| Consortium BFT | Permissioned non-voting replica | Permissioned non-voting replica. A validator seat is a separate role |
| Canton/Daml | Observer party on its own participant | Observer party on its own participant, apart from the synchronizer |

### Losing the dedicated synchronizer

**Desk analysis.** Only the first step has a model trace: with the sequencer down, no verdict is given.

1. **Lost.** Submissions get no verdict. Receipts go to Pending and holds stay. Nobody switches route or synchronizer.
2. **Fence.** Lab Operations confirms the old sequencer and mediator can no longer write to the database.
3. **Restore.** It restarts them on its own synchronously replicated database. An ordinary backup can lose commands accepted after it was taken [CANTON-NODE-RESTORE], which breaks S01's zero acknowledged loss.
4. **Check history.** Each participant reconnects from its last recorded event. One that is ahead of the restored synchronizer refuses to connect [CANTON-NODE-RESTORE]. Treat that as lost history.
5. **Wait for deduplication.** Keep submission and retry queues paused. Each restored participant must catch up and observe a synchronizer timestamp beyond its pre-restore stop time plus the configured ledger-time tolerance. This lets pre-restore submissions clear their sequencing window. An earlier same-ID retry could be accepted twice. [Canton recovery guidance](https://docs.canton.network/global-synchronizer/production-operations/node-backup-restore)
6. **Reconcile and resume.** Reconciliation replays both books against the last trusted checkpoint, checks the local replay roots and matches each Pending ID to both leg events and its original disposition. Rebuild the receipt outbox and deduplicate downstream deliveries by ID. Keep intake closed on any gap or mismatch. Serve known outcomes from the record and retry eligible unresolved submissions only after the wait and a check for prior execution.

**If history is withheld or missing, fail closed.** Intake stays shut, holds stay, and affected receipts move from Pending to Disputed. Participants still hold their own contracts and past events, but cannot finalise new trades. Moving to a new synchronizer needs both issuers and Reconciliation to agree the last common state. Failure to restore within 15 minutes, or any lost acknowledgement, fails the drill.

## Every S01 constraint

✓ fits by design, ✗ conflicts, ? unmeasured or undecided. None of these marks is a passed test.

| Question | Fenced writer | Existing Ethereum | Validity rollup | Validium | Consortium BFT | Canton/Daml |
|---|---|---|---|---|---|---|
| Which user and workflow are blocked today? | ? sponsor unconfirmed | ? same | ? same | ? same | ? same | ? same |
| What would be sufficient without new infrastructure? | ✓ replayable receipt by fill ID | ? S06 tests the contract | ✗ new infrastructure | ✗ new infrastructure | ✗ new infrastructure | ✗ new infrastructure |
| Who controls each asset register, issuance and correction? | ✓ registrar and issuer, writer commits | ✓ admin keys, base chain orders | ? upgrade keys add a controller | ? as rollup, plus committee | ✓ application roles | ✓ issuer signatories |
| What is the role-by-field disclosure policy? | ✓ access controls | ✗ outsiders read trades | ✗ outsiders read trades | ✗ committee and prover read both legs | ✗ validators read both legs | ? fits if legs are separate views and the operator metadata is cleared |
| What can fail or collude without violating safety? | ✓ one crash, storage intact | ✓ under 1/3 of stake | ✓ sequencer or prover | ? data holders affect recovery | ✓ under 1/3 of power | ✓ three of four confirmers if both legs are contested, one of two if only units are (*model*). One of two if only cash is contested (desk only) |
| Which components must remain available for progress? | ✓ writer, books, log | ✓ 2/3 of stake | ? sequencer, prover, Ethereum | ? as rollup, plus committee | ? over 2/3 of power, four operators unnamed | ? synchronizer and signatory participants |
| What makes the trade final and who verifies that event? | ✓ durable entry and replay | ✓ finalised checkpoint | ✓ finalised acceptance | ✓ finalised acceptance | ✓ precommit quorum | ✓ mediator verdict, own participant |
| What are the target throughput, burst size and duration? | ? unmeasured | ? 159M gas per slot for S01's mix, on invented gas, against a 60M default limit | ? unmeasured | ? unmeasured | ? unmeasured | ? unmeasured |
| What are the p99 limits for acknowledgement and finality? | ? unmeasured, 2 s ceiling | ✗ about 13 min | ✗ at least Ethereum's, hours in one example | ✗ at least Ethereum's | ? unmeasured | ? unmeasured |
| What is the per-trade budget including unsuccessful batches? | ? £0.0004 | ? £0.04 to £3.60 | ? £0.002 to £0.05 | ? £0.003 to £0.04 | ? £0.001 | ? £0.04 to £0.86 |
| What are the recovery time, recovery point and retention limits? | ? drill needed, off-host log required | ✓ public history, restore unmeasured | ? own archive needed, 18 days is under 30 | ✗ no recovery if holders withhold (*model*) | ? drill needed | ? synchronous replica needed for zero loss, own backups at the 30-day edge |
| Which machine profiles, cohorts, weights and guards apply? | ? none run | ? none run | ? none run | ? none run | ? none run | ? none run |
| Are the section 8 adoption limits accepted or amended in advance? | ? pending, engine only | ? same | ? same | ? same | ? same | ? same, no EVM involved |
| What is the maximum next spend, stop condition and review date? | ✓ 1 day proposed | ✓ none proposed | ✓ none proposed | ✓ none proposed | ✓ none proposed | ✓ 1.5 days proposed |

Costs are low-to-high desk ranges on mostly invented inputs, so every budget cell is **inconclusive**. They include failed attempts, as S01 requires. See the [cost model](../../experiments/finality/costs.py). The Canton range is a sensitivity on a Global Synchronizer figure: £0.86 is the list-price scenario and £0.04 assumes an invented 95% discount. The current price on a dedicated synchronizer is unknown.
