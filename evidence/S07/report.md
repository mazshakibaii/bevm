# S07 · Who orders, who recovers?

24 December 2026 · [#7](../../discovery/S07.md) · base `d0f84a98fce957a986728a33d03ce01e653b1256`, which includes prerequisite S01 (`ecaf31a`)

**Recommendation.** Keep the fenced writer for the lab. Take Canton/Daml on a dedicated synchronizer to one local drill, starting with transaction bytes, because at list price it costs about 17 times the S01 ceiling. Reject validium on recovery. Do not shortlist Ethereum, a rollup or BFT under the current S01 disclosure rules. G6 stays open.

Read next: [trust matrix](trust-matrix.md), [receipt states](receipt-states.md), [shortlist](shortlist.md).

## What was run and what was not

| Kind | Content |
|---|---|
| Executed | Frozen toy model, seven small state machines explored to closure, seven ablations, fault traces, cost arithmetic |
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
| Canton, honest confirmers | 202 | Second request rejected in sequence order |
| Canton, 1 of 2 confirmers Byzantine | 234 | The remaining honest confirmer |
| External cash | 14 | Release only after the bank outcome is reconciled |

Removing the rule or its assumption gave a counterexample each time:

| Change | Shortest failure found |
|---|---|
| Fence kept, parent check removed | W1 commits A, W2 takes over without restoring, W2 commits B |
| Valid proofs, no parent check | One finalised block accepts both |
| Release at block inclusion | A is reported final, then reorged out |
| 2 of 4 stakes or validators equivocate | Both sides reach quorum |
| Every Canton confirmer lies | Both requests get a commit verdict |
| Timeout releases the security lock | Sam gets the units back and the cash |

**A fence alone is not enough.** The parent check blocked the double commit even with the fence off. The fence still matters because it stops an old leader from writing at all.

**A proof alone cannot select order.** An eligibility proof covers holder, policy and time. A transition proof covers one parent, one input and one result. Neither statement mentions the rival proposal, so A and B both pass. A revoked grant passed the transition check and failed eligibility. An order for 101 units did the reverse. Only the ledger's single accepted successor settles the choice.

## Fault walkthrough

| Fault | Fenced writer | Ethereum | Rollup | Validium | BFT | Canton |
|---|---|---|---|---|---|---|
| Sequencer lost | Stall. W2 restores, B is refused after A | Another proposer | Nothing final until posted | Same as rollup | Another proposer | No verdict |
| Data withheld | Off-host log recovers. Without it, lost | Another node serves | Batch without data refused. Archive needed after pruning | **Final but unrecoverable if all withhold** | Honest peer serves | Missing confirmation times out to a rejection. Participant needs its own backup |
| Reorg or quorum loss | Not applicable | Included A disappears, B can finalise. 2 of 4 stakes finalise nothing | Follows Ethereum | Follows Ethereum | 2 of 4 decide nothing, the third completes it | Orderer quorum loss stalls |
| External cash pending | Keep the lock and reconcile with the bank. This holds on every route | same | same | same | same | same |

Cells about other proposers, peers and orderer quorum are desk analysis. The rest match recorded traces.

**Canton roles.** Bea, Sam, the TEST registrar and the cash issuer are parties hosted on participants, which store contracts and confirm their own views. Reconciliation needs its own participant as an observer of both legs. The synchronizer's sequencers order and deliver encrypted messages, and its mediators collect confirmations and issue the verdict. The mediator sees party identifiers, though not contents. The model assumes Sam and the registrar are both signatories of the holding.

## Cost per final trade, GBP

S01's workload gives 11.7M inputs and 9,945,000 final trades a month. Every figure divides by final trades and includes the 10 expired or competing inputs per 85 finals, 5% wasted proofs, recovery days and labour at £800.

| Route | Low | Base | High | Monthly finals to cover fixed cost at £0.05 |
|---|---:|---:|---:|---:|
| Fenced writer | 0.0004 | 0.0004 | 0.0004 | 84,000 |
| Existing Ethereum | 0.036 | **0.360** | 3.598 | 88,000 |
| Validity rollup | 0.002 | 0.008 | 0.046 | 240,000 |
| Validium | 0.003 | 0.008 | 0.041 | 308,000 |
| Consortium BFT | 0.001 | 0.001 | 0.001 | 240,000 |
| Canton/Daml | 0.044 | **0.861** | 0.861 | 220,000 |

- Gas use and prices, ETH at $3,000, $1.30 to the pound, batch size, proof price, infrastructure and operations days are **invented**. [costs.py](../../experiments/finality/costs.py) marks each input.
- Canton's $60/MB and "about $1 for a typical transaction" come from [CIP-0129](https://github.com/canton-foundation/cips/blob/8e694e509c47ecb59e5731289882b350e3186372/cip-0129/cip-0129.md), approved 23 October 2026. It extends the charge to dedicated synchronizers, estimated for Q1 2027. Volume discounts are not yet set. The low case assumes 95% off.
- Until then dedicated synchronizers pay licence fees. No public price was found, so today's Canton cost is unknown.
- The fixed costs look small only because S01's volume is large. At 1,000 finals a month every route fails.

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
| Red, three times | Missing `routes` module, then 6 of 9 tests erroring on missing routes, then missing cost and run modules |
| S07 tests | 15 passed in under 1 s, including exact replay of `results.json` |
| `verify.sh` | 19 repository tests and 10 kit tests passed, kit hashes intact, 10,000 toy traces |

The frozen model checks conservation, unique receipts, retry and stale-parent handling over four-command sequences on one in-memory ledger. It has no holds, writers, crashes, networks or proofs.

## Limits

- The models cover one parent and two proposals. BFT rounds, validator locks, slashing, view encryption, Canton's exact lock handling, and escape contracts are abstracted. They check rule logic only, and nothing about liveness or time.
- Four equal stakes stand in for Ethereum's validator set.
- Rollup and validium timings come from one example system each. Other deployments differ.
- [Sources](sources.json) lists 26 official pages with dates and hashes of the fetched bytes. Some pages are undated, and HTML hashes can change without a content change.
- The research skill asks for a background agent and the prototype skill for an HTML demo. The brief ruled out the first. A replayable command replaced the second.

## Spend

About 0.03 person-days (roughly 10 minutes of agent time at 8 h/day), including setup, research and failed checks. Cap 1. Host review is not included. No large files were kept.

## Decisions needed

1. **Product and Privacy:** confirm that outsiders and other members may see no trade fields. Relaxing this reopens Ethereum and BFT.
2. **Settlement:** confirm that the TEST registrar and cash issuer would run or appoint Canton participants.
3. **Finance:** confirm the £0.05 ceiling and ask for a discounted traffic price before any Canton work beyond the byte count.
