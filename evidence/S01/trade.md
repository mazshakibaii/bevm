# One gross fill · proposed lab rules

24 December 2026. Product owns these synthetic identities and terms. Settlement owns the controls below. Both sign-offs are pending. The [worked example](../../parity/BEVM-Handover.md#worked-trade-and-failure-cases) fixes the arithmetic.

In domain LAB1, buyer Bea buys 100 units of TEST from seller Sam at £10 per unit. Match M1, fill F1 and instruction I1 bind both participant grants, their nonces, both asset IDs, integer amounts (100 × 1,000 = 100,000 pence), scales (0 and 2), parent P0, policy v1, expiry tick 20 exclusive and rules v1. Ignore trading fees. Account separately for protocol gas and nonce.

| Leg | Proposed register of record | Issue, freeze and correct | Move and commit |
|---|---|---|---|
| TEST | Lab Securities book | Test registrar alone | Sam authorises delivery to Bea. Lab writer commits both books together. |
| GBP-test | Lab Pence book | Test cash issuer alone | Bea authorises payment to Sam. The same fenced writer commits. |

Issuers seed before matching. Freeze blocks movement. Corrections require a new authorised, linked entry. The venue sequences accepted orders by durable ingress sequence, breaks simultaneous arrivals by participant then client ID and applies price then sequence priority. Cancels apply only to unmatched quantity. A match creates obligations. The router binds one route. Observers can replay only.

| Stage | Bea settled (units, pence) | Sam settled (units, pence) | Available |
|---|---|---|---|
| Before reservation | (0, 100000) | (100, 0) | Same as settled |
| Both reserved | (0, 100000) | (100, 0) | Both (0, 0) |
| Success | (100, 0) | (0, 100000) | Same as settled |
| Definitive abort | (0, 100000) | (100, 0) | Same as settled |

The available balance equals settled less active holds and frozen amounts, counting overlapping restrictions once. The abort row assumes release of both holds and no other restrictions.

1. At commit check current grants, freeze and revocation against the pinned policy and authoritative tick. Expiry at tick 20 or earlier revocation rejects with reason. Stage delivery then payment. Any second-leg failure discards both asset changes and success events. Record the rejection and release holds on definitive failure. A reverting valid EVM transaction still consumes gas and advances nonce.
2. Check domain and ID before fresh execution. An identical retry returns the saved disposition and reference even after the parent advances. Changed terms conflict. A second ID proposing a successor to P0 loses the atomic parent and next-sequence check once the first wins. Record stale parent and release only the loser's holds. Reconsideration needs fresh authority and a new ID.
3. Persist both deltas, hold consumption, ID and terms, disposition, resulting root and outbox atomically under one writer epoch. A lost reply leaves the observer pending. Query I1 on that route, fence a failed writer, restore the checkpoint and replay through the durable head. Keep holds on uncertainty, dispute inconsistent evidence and never reroute.
4. Only report **lab final** when Reconciliation's verifier matches the durable canonical entry, epoch, parent, order, terms, policy, success and both balances to independent replay. Reconcile the outbox by ID. External cash still pending at lock expiry requires both issuers to reconcile before release. An external route needs its own finality predicate.
