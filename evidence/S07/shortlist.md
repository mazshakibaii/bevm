# Shortlist for G6

Provisional. Protocol and the operators own G6 and nothing here approves it. Drill estimates are person-days of effort and are unmeasured.

## 1. Fenced writer, kept as the lab route

It fits S01's disclosure and cost limits and has the fewest parts. It gives no protection from its operator.

**Next drill, 1 day.** Use a real durable store. Kill the writer before commit, after commit and before reply. Restore from an off-host log, then attempt a write from the old epoch.

**Reject if** two successors commit, any acknowledged trade is lost, restore exceeds 15 minutes, p99 finality exceeds 2 s, or members refuse a single operator.

## 2. Canton/Daml on a dedicated synchronizer, conditional

It is the only multi-party route here whose design can match the S01 disclosure rules. **At list price it fails the cost ceiling by about 17 times**, so the drill starts with bytes.

**Next drill, 1.5 days, local network only.**

1. Measure sequenced bytes for one DvP, one rejection and one timeout. Stop here if the price cannot work.
2. Submit A and B against the same holdings. Expect one commit and one rejection.
3. Dump what each participant, sequencer and mediator stores. Compare it with the field table.
4. Stop the sequencer, then a signatory participant. Restore from backup and time it.

**Reject if** any of these holds:

- Bytes × obtainable price exceeds £0.05 per final trade. At $60/MB that allows about 950 bytes per final trade. At the "typical" size it needs about $3.41/MB, a 94% discount.
- An issuer or the synchronizer sees a field S01 withholds from it.
- Both proposals commit, or restore loses an acknowledged trade.
- The TEST registrar and cash issuer will not run or appoint confirming participants.

## Not shortlisted

| Route | Reason | Reopen if |
|---|---|---|
| Existing Ethereum | Public fields, about 13 minutes to finality, base cost £0.36, and 100 trades/s needs three times the default gas limit | S01 accepts public data, slower finality and lower volume. S06 can still test the contract locally |
| Validity rollup | Public data and Ethereum-bound finality. Encryption adds key recovery | S01 accepts slower finality, and an encrypted-data recovery design exists |
| Validium | **Rejected on recovery.** A final state can be unrecoverable if every data holder withholds. The committee also reads both legs | Each party can hold enough data to exit alone |
| Consortium BFT | Validators read both legs. Four independent operators are not named | Members accept that visibility and four operators commit |

Two designs are rejected outright because they have no authoritative conflict rule: accepting any valid proof, and a fenced writer without a parent check.

This departs from the handover's suggestion of an Ethereum-compatible ledger for the first independent demonstration. The S01 disclosure and finality rows, frozen later, rule it out as a settlement route.
