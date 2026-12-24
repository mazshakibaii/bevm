# Shortlist for G6

Provisional. Protocol and the operators own G6 and nothing here approves it. Drill estimates are person-days of effort and are unmeasured.

## Pass bar for both drills

These are the S01 ceilings, applied the same way to each candidate. Missing any one fails the drill, and an unmeasured one leaves it inconclusive.

| Measure | Limit |
|---|---|
| Load | 100 inputs/s for 1 h, then 500/s for 60 s, in S01's mix, with zero dropped inputs |
| Acknowledgement, ingress to durable | p99 at most 100 ms in both phases |
| Finality, ingress to verified lab final | p99 at most 2 s in both phases |
| Restore of verified service | At most 15 minutes |
| Acknowledged trades lost | 0 |
| Cost per final trade, failures included | At most £0.05 |

## 1. Fenced writer, kept as the lab route

Its design fits S01's disclosure rules and it has the fewest parts. It gives no protection from its operator.

**Next drill, 1 day.** Use a real durable store. Kill the writer before commit, after commit and before reply. Restore from an off-host log, then attempt a write from the old epoch. Run the S01 load, and price the measured resources.

**Reject if** it misses the pass bar, two successors commit, or members refuse a single operator.

## 2. Canton/Daml on a dedicated synchronizer, conditional

It is the only multi-party route here whose design can match the S01 disclosure rules. Proposed operator: **Lab Operations** runs the sequencer and mediator, and the [role map](trust-matrix.md#proposed-canton-roles-both-legs) assigns both legs.

**Entry condition.** Privacy clears Lab Operations in S01 to see party relationships, recipients, timing and message sizes. Without that clearance this candidate drops out.

**Cost is inconclusive.** The current price on a dedicated synchronizer is unknown. CIP-0129 plans to extend the Global Synchronizer's charge to dedicated ones, with Q1 2027 only an estimate. As a desk sensitivity, only **£0.86** per final trade is the list-price scenario. The low case of £0.04 assumes an **invented 95% discount** that nobody has offered. The ceiling is £0.05, so the drill starts with bytes.

**Next drill, 1.5 days, local network only.**

1. Measure sequenced bytes for one DvP, one rejection and one timeout. Stop here if the price cannot work.
2. Submit A and B against the same TEST and GBP-test holdings. Expect one commit and one rejection. Repeat with a second buyer, so only the units are contested.
3. Dump what each participant, sequencer and mediator stores. Compare it with the field table.
4. Kill the dedicated sequencer under load and restore it from its own replicated database, following the [recovery steps](trust-matrix.md#losing-the-dedicated-synchronizer). Repeat with part of its history withheld and expect intake to stay shut.
5. Inject separate outages of Bea’s submitting participant, the TEST registrar’s participant and the cash issuer’s participant, each with a command in flight. Time each restore through deduplication recovery, root checks and outbox rebuild. Try a retry during the wait and require the router to hold it. Afterwards require the saved disposition and a single economic effect and downstream receipt.
6. Run the S01 load, with the auditor and Lab Operations observers connected.

**Reject if** it misses the pass bar or any of these holds:

- Measured bytes × a quoted price exceeds £0.05 per final trade. At the $60/MB sensitivity figure and the desk fixed cost, the allowance is **1,059 bytes per final trade**, or **948 bytes per submission** at S01's 95 submissions per 85 finals.
- An issuer or the synchronizer operator sees a field S01 withholds from it.
- Both proposals commit, or the route finalises a trade while sequencer history is missing.
- The TEST registrar and cash issuer will not run or appoint confirming participants.

## Not shortlisted

| Route | Reason | Reopen if |
|---|---|---|
| Existing Ethereum | **Rejected on disclosure and finality**, with public fields and about 13 minutes to finality. Cost (£0.04 to £3.60) and throughput are inconclusive | S01 accepts public data, slower finality and lower volume. S06 can still test the contract locally |
| Validity rollup | **Rejected on disclosure and finality**, with public data and Ethereum-bound finality. Encryption adds key recovery. Cost (£0.002 to £0.05) is inconclusive | S01 accepts slower finality, and an encrypted-data recovery design exists |
| Validium | **Rejected on recovery.** A final state can be unrecoverable if every data holder withholds. The committee also reads both legs. Cost (£0.003 to £0.04) is inconclusive | Each party can hold enough data to exit alone |
| Consortium BFT | **Rejected on disclosure.** Validators read both legs, and four independent operators are not named. Cost (about £0.001) is inconclusive | Members accept that visibility and four operators commit |

Two designs are rejected outright because they have no authoritative conflict rule: accepting any valid proof, and a fenced writer without a parent check.

This departs from the handover's suggestion of an Ethereum-compatible ledger for the first independent demonstration. The S01 disclosure and finality rows, frozen later, rule it out as a settlement route.
