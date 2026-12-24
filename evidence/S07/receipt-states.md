# Receipt states

Proposed, desk analysis. `Pending` means the outcome is unknown, so it never leads straight to a terminal state.

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Rejected
  Received --> Expired
  Received --> Ordered
  Ordered --> Executed
  Ordered --> Rejected
  Ordered --> Expired
  Executed --> Committed
  Executed --> Rejected
  Executed --> Pending
  Committed --> Finalised
  Committed --> Ordered
  Committed --> Pending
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
- **Pending** covers a lost reply, lost sequencer, quorum loss and unreconciled external cash. Query the same ID on the same route and keep the holds.
- **Disputed** covers inconsistent evidence or a broken trust assumption. A named owner resolves it with a linked entry. History is not rewritten.

| Route | Committed when | Finalised when |
|---|---|---|
| Fenced writer | Log entry durable under the current epoch | Independent replay matches (S01 *lab final*) |
| Existing Ethereum | Successful receipt in the head chain | A finalised checkpoint covers the receipt |
| Validity rollup, validium | Settlement contract accepts the batch | A finalised checkpoint covers that acceptance and any execution delay has passed |
| Consortium BFT | More than 2/3 of voting power precommits | Same event, verified against the known validator set |
| Canton/Daml | Mediator commit verdict sequenced | Participant emits the committed update and Reconciliation's own participant agrees |

If cash is external, Finalised also requires reconciled evidence from the cash issuer.
