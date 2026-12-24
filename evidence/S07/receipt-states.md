# Receipt states

Proposed, desk analysis. `Pending` means the outcome is unknown, so it never leads straight to a terminal state.

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Rejected
  Received --> Expired
  Received --> Ordered
  Received --> Pending
  Ordered --> Executed
  Ordered --> Rejected
  Ordered --> Expired
  Ordered --> Pending
  Executed --> Committed
  Executed --> Rejected
  Executed --> Pending
  Committed --> Finalised
  Committed --> Ordered
  Committed --> Pending
  Pending --> Received
  Pending --> Ordered
  Pending --> Committed
  Pending --> Disputed
  Finalised --> Reconciled
  Finalised --> Disputed
  Disputed --> Finalised
  Disputed --> Rejected
  Rejected --> [*]
  Expired --> [*]
  Reconciled --> [*]
```

- **Rejected** covers a stale parent, failed eligibility, invalid transition and a Canton reject or timeout verdict. It needs an authoritative disposition before holds are released.
- **Expired** means the ledger proves the instruction was never committed and its expiry has passed. A client timeout gives Pending.
- **Committed to Ordered** is a base-chain reorg before finality. Fenced writer, BFT and Canton have no such edge within their trust assumptions.
- **Pending** covers a lost reply, lost sequencer, quorum loss and unreconciled external cash. A sequencer can be lost before or after ordering, so Received and Ordered both lead here. Query the same ID on the same route and keep the holds. Return to Received only if the ledger shows the ID was never ordered.
- **Disputed** covers inconsistent evidence or a broken trust assumption. A named owner resolves it with a linked entry. History is not rewritten.

| Route | Committed when | Finalised when |
|---|---|---|
| Fenced writer | Log entry durable under the current epoch | Independent replay matches (S01 *lab final*) |
| Existing Ethereum | Successful receipt in the head chain | A finalised checkpoint covers the receipt |
| Validity rollup, validium | Settlement contract accepts the batch | A finalised checkpoint covers that acceptance and any execution delay has passed |
| Consortium BFT | More than 2/3 of voting power precommits | Same event, verified against the known validator set |
| Canton/Daml | Mediator commit verdict sequenced | Participant emits the committed update and Reconciliation's own participant agrees |

If cash is external, both the cash issuer and the TEST registrar must reconcile before the lock is released or the units are delivered. Until then the receipt stays Pending.
