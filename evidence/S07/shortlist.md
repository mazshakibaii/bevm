# Shortlist for G6

Provisional. Protocol and the operators own G6 and nothing here approves it. Drill estimates are person-days of effort and are unmeasured.

## 1. Fenced writer, kept as the lab route

Its design fits S01's disclosure rules and it has the fewest parts. It gives no protection from its operator.

**Next drill, 1 day.** Use a real durable store. Kill the writer before commit, after commit and before reply. Restore from an off-host log, then attempt a write from the old epoch.

**Reject if** two successors commit, any acknowledged trade is lost, restore exceeds 15 minutes, p99 finality exceeds 2 s, or members refuse a single operator.

## 2. Canton/Daml on a dedicated synchronizer, conditional

It is the only multi-party route here whose design can match the S01 disclosure rules. Proposed operator: **Lab Operations** runs the sequencer and mediator, and the [role map](trust-matrix.md#proposed-canton-roles-both-legs) assigns both legs.

**Entry condition.** Privacy clears Lab Operations in S01 to see party relationships, recipients, timing and message sizes. Without that clearance this candidate drops out.

**Cost is inconclusive.** The current price on a dedicated synchronizer is unknown. CIP-0129 plans to extend the Global Synchronizer's charge to dedicated ones, with Q1 2027 only an estimate. Applying that figure as a desk sensitivity gives £0.04 to £0.86 per final trade against a £0.05 ceiling, so the drill starts with bytes.

**Next drill, 1.5 days, local network only.**

1. Measure sequenced bytes for one DvP, one rejection and one timeout. Stop here if the price cannot work.
2. Submit A and B against the same TEST and GBP-test holdings. Expect one commit and one rejection. Repeat with a second buyer, so only the units are contested.
3. Dump what each participant, sequencer and mediator stores. Compare it with the field table.
4. Stop the sequencer, then the TEST registrar's participant, then the cash issuer's. Restore from backup and time it.

**Reject if** any of these holds:

- Measured bytes × a quoted price exceeds £0.05 per final trade. At the $60/MB sensitivity figure and the desk fixed cost, the allowance is **1,059 bytes per final trade**, or **948 bytes per submission** at S01's 95 submissions per 85 finals.
- An issuer or the synchronizer operator sees a field S01 withholds from it.
- Both proposals commit, or restore loses an acknowledged trade.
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
