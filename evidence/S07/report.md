# S07 · Who orders, who recovers?

24 December 2026 · [#7](../../discovery/S07.md) · base `d0f84a98fce957a986728a33d03ce01e653b1256`, which includes prerequisite S01 (`ecaf31a`)

**Recommendation.** Keep the fenced writer for the lab. Take Canton/Daml on a dedicated synchronizer to one local drill, on two conditions: S01 clears the proposed operator, Lab Operations, to see transaction metadata, and measured bytes can meet the cost ceiling. Reject validium on recovery. Do not shortlist Ethereum, a rollup or BFT under the current S01 disclosure rules. G6 stays open.

Read next: [trust matrix](trust-matrix.md), [receipt states](receipt-states.md), [shortlist](shortlist.md).

## What was run and what was not

| Kind | Content |
|---|---|
| Executed | Frozen toy model, seven small state machines explored to closure, eight ablations, fault traces, cost arithmetic |
| Stub | `transition_valid` re-executes the toy trade where a real route would verify a proof. Data evidence and signatures are booleans |
| Desk analysis | Trust matrix, privacy, cost inputs, S01 mapping, drill estimates |
| Not done | Any network, ledger, prover, Canton node, durable store, timing or byte measurement |

## Two valid successors

Proposals A and B each move all 100 units for 100,000 pence from the same parent root at index 1. Both pass eligibility and the stub transition check, and their post-roots differ. [Results](results.json) hold the roots and every trace.

Each safe configuration was explored until no new state appeared, with no state where both are final and no final trade reversed:

| Route model | States | What stopped the second commit |
|---|---:|---|
| Fenced writer | 24 | Parent check in the durable log |
| Existing Ethereum | 2,328 | Contract check on the finalised branch |
| Rollup and validium contract | 2,328 | Prior-root check, with stub proof and data flag |
| BFT, 1 of 4 Byzantine | 108 | More than 2/3 quorum, honest validators vote once |
| Canton, honest confirmers on both legs | 2,610 | Second request rejected in sequence order |
| Canton, only the cash issuer honest | 4,002 | The one honest confirmer, because both legs are contested |
| External cash | 14 | Release only after the bank outcome is reconciled |

Removing the rule or its assumption gave a counterexample each time:

| Change | Shortest failure found |
|---|---|
| Fence kept, parent check removed | W1 commits A, W2 takes over without restoring, W2 commits B |
| Valid proofs, no parent check | One finalised block accepts both |
| Release at block inclusion | A is reported final, then reorged out |
| 2 of 4 stakes or validators equivocate | Both sides reach quorum |
| All four Canton confirmers lie | Both requests get a commit verdict |
| Rivals share only the units, both TEST confirmers lie | Both commit. Honest cash confirmers see no conflict |
| Timeout releases the security lock | Sam gets the units back and the cash |

**A fence alone is not enough.** The parent check blocked the double commit even with the fence off. The fence still matters because it stops an old leader from writing at all.

**A proof alone cannot select order.** An eligibility proof covers holder, policy and time. A transition proof covers one parent, one input and one result. Neither statement mentions the rival proposal, so A and B both pass. A revoked grant passed the transition check and failed eligibility. An order for 101 units did the reverse. Only the ledger's single accepted successor settles the choice.

## Fault walkthrough

**Executed traces.** Each outcome is asserted by hand in the tests. "Recovers" means one supplied log replayed to the accepted root. No copy was fetched from anywhere.

| Fault | Fenced writer | Ethereum | Rollup | Validium | BFT | Canton |
|---|---|---|---|---|---|---|
| Sequencer lost | W2 restores, B is refused after A. Stale W1 cannot append | None run | Nothing final | Nothing final | None run | No verdict |
| Bad proof (stub flag) | None run | None run | Refused | Refused | None run | None run |
| Data withheld | Recovers from the off-host log. Without it, lost | Recovers from a second copy | Batch without data refused. After pruning, recovers only from an archive | Unattested batch refused. **Final but unrecoverable if all withhold**, recovers if one serves | Recovers from a peer's copy | Missing confirmation from the TEST registrar or the cash issuer ends in rejection. No backup, no recovery |
| Reorg or quorum loss | None run | Included A disappears, B finalises. 2 of 4 stakes finalise nothing | Accepted batch A disappears, B finalises | Same contract model, same outcome | 2 of 4 decide nothing, the third completes it | None run |

External cash has three traces of its own, independent of route. Lock expiry with the bank pending keeps the lock. A bank outcome of settled leads to delivery, and failed leads to release.

**Desk only, not executed:**

- Ethereum and BFT continue with another proposer when one is lost.
- A rollup user can queue work on L1, and a validium user can freeze and exit, if the deployed contracts allow it.
- Real nodes, validators or committee members would serve the copies assumed above.
- Loss of the Canton orderer quorum stalls the route, and a restored participant catches up from the sequencer.

**Canton roles.** Sam and the TEST registrar confirm the TEST leg. Bea and the cash issuer confirm the GBP-test leg. Reconciliation observes both. Lab Operations is the proposed operator of the sequencer, which orders and delivers encrypted messages, and the mediator, which collects confirmations and issues the verdict. The mediator sees party identifiers, though not contents, so S01 must clear that metadata first. The [role map](trust-matrix.md#proposed-canton-roles-both-legs) covers every party.

## Cost per final trade, GBP

**Desk analysis, inconclusive.** Most inputs are invented and nothing here is a tariff or a quote. No route is rejected on cost.

S01's workload gives 11.7M inputs and 9,945,000 final trades a month. Every figure divides by final trades and includes the 10 expired or competing inputs per 85 finals, 5% wasted proofs, recovery days and labour at £800.

| Route | Low | Base | High | Monthly finals to cover fixed cost at £0.05 |
|---|---:|---:|---:|---:|
| Fenced writer | 0.0004 | 0.0004 | 0.0004 | 84,000 |
| Existing Ethereum | 0.036 | 0.360 | 3.598 | 88,000 |
| Validity rollup | 0.002 | 0.008 | 0.046 | 240,000 |
| Validium | 0.003 | 0.008 | 0.041 | 308,000 |
| Consortium BFT | 0.001 | 0.001 | 0.001 | 240,000 |
| Canton/Daml | 0.044 | 0.861 | 0.861 | 220,000 |

- The scenarios vary fees only. Fixed costs are single invented guesses, so the flat fenced and BFT rows do not show certainty. At 1,000 finals a month every route exceeds the ceiling on these inputs.
- [costs.py](../../experiments/finality/costs.py) marks each input as invented, sourced or an S01 target.
- **Canton.** The base case uses the $60/MB and "about $1 for a typical transaction" quoted in [CIP-0129](https://github.com/canton-foundation/cips/blob/8e694e509c47ecb59e5731289882b350e3186372/cip-0129/cip-0129.md). The low case assumes 95% off. The price that would apply to this project is unknown.
- **Canton byte allowance** at that reference price: 1,059 bytes per *final trade*, or 948 bytes per *submission*, since 95 submissions produce 85 finals.
- **Ethereum gas per 12 s slot**, using invented gas per trade: 159M for S01's mix at 100 *inputs*/s (85 succeed, 10 fail, 5 retries stay off chain), or 180M for 100 *successful* trades/s. The documented client default limit is 60M. Real gas per trade is unmeasured, so throughput is inconclusive too.

## Reproduce

Linux 7.0 x86-64, Python 3.12.3, standard library only, from the repository root:

```sh
python3 -B parity/tools/settlement_model.py
python3 -B experiments/finality/run.py            # add --write to refresh results.json
python3 -B -m unittest tests/test_finality.py -v
bash tools/ci/verify.sh
```

| Check | Observed |
|---|---|
| Red before each step | Missing `routes` module, then 6 of 9 tests erroring on missing routes, then missing cost and run modules, then 5 of 22 failing before the two-leg Canton, walk and unit fixes |
| Mutations | Removing the fence, proof, data, finality or root check each failed a hand-derived test |
| S07 tests | 22 passed in under 1 s, including hand-written walk outcomes and exact replay of `results.json` |
| `verify.sh` | 26 repository tests and 10 kit tests passed, kit hashes intact, 10,000 toy traces |

The frozen model checks conservation, unique receipts, retry and stale-parent handling over four-command sequences on one in-memory ledger. It has no holds, writers, crashes, networks or proofs.

## Limits

- The models cover one parent and two proposals. BFT rounds, validator locks, slashing, view encryption, Canton's exact lock handling, and escape contracts are abstracted. They check rule logic only, and nothing about liveness or time.
- Four equal stakes stand in for Ethereum's validator set.
- Rollup and validium details come from published documentation for one example system each. No deployment was checked.
- [Sources](sources.json) lists 26 official pages with dates and hashes of the fetched bytes. Some pages are undated, and HTML hashes can change without a content change.

## Spend

About 0.03 person-days (roughly 12 minutes at 8 h/day), including setup, research, failed checks and review fixes. Cap 1. Independent review time is not included. No large files were kept.

## Decisions needed

1. **Product and Privacy:** confirm that outsiders and other members may see no trade fields. Relaxing this reopens BFT, and Ethereum if slower finality is also accepted. Separately, decide whether Lab Operations may see Canton metadata.
2. **Settlement:** confirm that the TEST registrar and cash issuer would run or appoint Canton participants.
3. **Finance:** confirm the £0.05 ceiling and obtain a quoted traffic price before any Canton work beyond the byte count.
