# G5 and G6 · Candidate work for the owners

24 December 2026 · provisional · **no approval, commitment or new queue entries**

## Choose the next user outcome

The proposed reconciler needs one receipt for a lost reply. Ask the sponsor to demonstrate today's workaround first. The following are planning estimates in person-days to the next review. Costs overlap where a simulator hosts a contract. They are alternatives or conditional extensions, never a package to add together.

| Path | Incremental ceiling if commissioned | What the user could verify |
|---|---:|---|
| Keep REVM | 0 to reuse S06 | Replay the one-ledger exchange now. No durable receipt yet. |
| Ordinary contracts in REVM | 7 for D01 + D02 | Query by fill after loss of a reply and reconcile balances. Preferred. |
| Restricted fixed module | 3 more for D03 | Compare the very same receipt and rights. Ten total for stage 1B. |
| Existing client such as pinned Geth | 2 for an optional local differential, outside stage 1B | Check one transaction and receipt independently if simulator fidelity blocks progress. Stop on mismatch. Client operation, sync and network authority remain unpriced. |
| Fund BEVM | 15 for stage 1A if G1 passes | One transfer, reverted child and fork boundary. Leaves the user's recovery gap intact. |
| Drill a route | 1 for the writer or 1.5 for Canton, separate later review | Try to recover the same trade after a crash or partition. No live connectivity. |

## G5 · Keep contracts as the baseline

Settlement and Assurance own this open gate. [S06](../S06/report.md) establishes atomic rollback of both economic legs in memory. A plain revert can consume gas and nonce and leave the instruction retryable. The wrapper can preserve a terminal business disposition. Neither proves permission, durable reservation, confidentiality, liveness or legal ownership. Test a [fixed command](../S06/host-command.md) before considering any guest runtime. No sponsor has demonstrated a necessary portable, metered third-party program, a hard requirement missed by both designs or funding for its audit.

**Proposed ceiling for one separate mandate, 10 days total including testing and review.** Each stage stops at its cap. Reallocate nothing automatically.

| Slice and proposed owner | Days | Demonstration | Stop and revisit |
|---|---:|---|---|
| D01 · Product and Settlement | 2 | Reconciler and both issuers agree a synthetic policy, grant, expiry, revocation and disclosure example. | Stop without a sponsor or register owner. Resume on dated authority and acceptance. |
| D02 · Settlement engineering and Operations | 5 | Capture orders, match, reserve both assets, settle or abort, recover after a lost reply, export the receipt. Replay checks balances, holds, fees, nonce, logs, duplicate and competing claims. | Pause on any lost acknowledgement, double use, privacy leak or unexplained mismatch. Revisit after a corrected invariant and regression test. |
| D03 · Assurance and host engineering | 3 | Run the same commands through a fixed allowlist. Compare maintenance, trust, disclosure, cost and results with D02. | Stop at equivalent coverage or any safety loss. Revisit native research only on the documented G5 requirement and funded audit. |

## G6 · Retain simulation

Protocol and operators own this open gate. [S07](../S07/report.md) models conflict rules with one parent and two proposals. Proof, availability and signatures are assumptions. No actual validator set, ordering service, private-data enforcement, recovery timing or cost quote was tested. The [matrix](../S07/trust-matrix.md) and [drill limits](../S07/shortlist.md) apply in full.

1. **Fenced writer in the lab.** Operations would order commits by epoch, parent and sequence. A fence alone permits two successors across takeover. Require a durable atomic log and outbox, restore and reject the stale writer. Reconciliation must independently verify terms, policy, canonical entry, both balances and replay before lab final. Stop if participants reject one trusted operator or a conflicting successor commits. Revisit on accepted trust assumptions and a demonstrated restore.
2. **Canton/Daml only conditionally.** Before any drill require permission for synchronizer metadata and a credible byte price. The desk sensitivity is £0.861 per final against a proposed £0.05 ceiling. The lower scenario assumes an unoffered discount. If cleared, Protocol and issuer operators would test conflicting requests, missing confirmations and participant recovery locally. Stop on excess cost, disclosure or double confirmation. Revisit only with a new quote, rights or recovery evidence.

Ethereum, rollup and BFT routes fail the proposed disclosure screen. Validium additionally risks unavailable recovery data. Reconsider only on changed requirements or demonstrable mitigations. The S01 test registrar and cash issuer control their own books. The venue sequences matches, Lab Operations retains replay data, and Reconciliation verifies it. Parties and issuers see only authorised fields. No live key custodian, proof provider or production operator has accepted responsibility.

**Before any selection**, require F01–F05 assessment and the chosen drill. Proposed limits are 100 inputs/s for one hour, 500/s for 60 seconds, zero dropped, p99 durable acknowledgement within 100 ms and verified final within 2 s. Require restore within 15 minutes, zero acknowledged loss, at least 30 days of replay data, at most £0.05 per unique final including failures and at most two maintenance days per release month. All remain unverified. If evidence conflicts, pause, retain holds, restore the last verified checkpoint, replay and reconcile by ID with both issuers. Never reroute a pending instruction. No production checkpoint exists.

Return to the owners at the next scope review or 8 January 2027, whichever comes first. Keep Beth, BloodVM, network selection, pilots and production writes outside this proposal.
