# S06 | Fixed host command, sketch only

Nothing here is implemented or measured. D03 owns the test. The operator controls every release and the command does one thing, so it needs no bytecode, loader, metering or guest.

```text
SettleDvpV1 {
  version = 1, domain, epoch,            // reject unknown version, foreign domain, fenced writer
  id, match_id, fill_id,                 // non-zero, fixed 32 bytes
  buyer, seller,
  units, unit_pence,                     // u64, checked product
  parent, policy = 1, rules = 1, expiry,
  buyer_grant, seller_grant              // references checked against the pinned policy view
}
-> Settled { sequence, head } | Rejected { reason } | Replayed { saved } | Conflict | HostFault
```

1. The allowlist holds exactly this command and a read-only `Query { id }`. The asset pair is host configuration, never an argument. Unknown tags or trailing bytes fail to decode.
2. A pure function takes the command and a pinned view (balances, holds, freezes, grants, head, tick) and returns a decision and deltas. It has no clock, network, storage or key access.
3. The host commits both deltas, hold consumption, record, head and outbox in one storage transaction under the current epoch. Check order matches the contract so both can replay the same instructions.
4. `Rejected` is limited to the contract's seven business reasons. A missing read, storage error or panic is `HostFault`. It writes nothing and leaves the ID pending.

| | Contract | Fixed command | Native guest |
|---|---|---|---|
| Third-party programs | Yes, metered by the EVM | No | Yes, new metering and audit |
| Trust | Contract, issuers, ledger | Also the operator's binary and database | Also a new verifier and runtime |
| Independent replay | Any EVM | Needs a second implementation | Needs a second runtime |
| Field disclosure | Visible to node readers | Operator can filter by role | Depends on the host |
| Gas and nonce reconciliation | Required | None | New rules |

Use it in one of two ways. It can **propose** a call to the existing contract, which stays authoritative. Or it can **be** the register writer, which is a separate network profile and must never be reported as Ethereum behaviour. Prefer the first. The second is worth testing when operator-filtered disclosure or fee-free settlement is a confirmed requirement.
