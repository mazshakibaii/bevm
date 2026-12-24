# BEVM | Engineering handover and development roadmap

**Decision memo and delivery guide · 23 December 2026 · Revision 2**

**Recommended first commitment**  Cap discovery at ten person-days. Aim to give the first user an independently replayable trade and give the engineering team a credible reason to adopt or reject Blood. Defer funding for a networked client, a new contract runtime and a validator network until their individual gates pass.

**How to use this guide**  Product and engineering leads should begin with sections 1–3. Protocol designers can go straight to sections 4–6. Benchmark owners should freeze sections 7–8 before timing. Implementation agents should read section 9, then use the exact release criteria in section 10 and task IDs in section 11. The companion kit contains the offline checklist, test runners, templates and reproducible input data.

**Working status**  The kit contains planning, evidence tooling and local examples. All nine gates are open. The budgets, workload sizes and thresholds below are proposed starting values. No measured BEVM advantage, upstream fixture pass rate or production readiness is claimed.

## 1. The three products

The long-term goal is to run the lifecycle of a trade from order entry to an independently reconcilable settlement receipt. A trade ID must let an operator reconstruct the exact authorised inputs, order of events, active rules, delivery of assets, cash movement and evidence of finality. That is the test of vertical integration, even if an existing engine or network supplies some layers.

| Product | First user and job | Deliverable and boundary | Independent outcome |
|---|---|---|---|
| **BEVM** · Blood Ethereum Virtual Machine | A developer embedding Ethereum execution in a simulator, builder, test system or node | An Ethereum-equivalent library in Blood, stable host contract, frame and transaction execution, diagnostics and an optional block package. Fork behaviour follows Ethereum. | A useful engine or independent test implementation without a node or proprietary chain. Compare with **REVM**. |
| **Beth** · Blood Ethereum execution client | An operator who needs control of block validation, payload building, storage or sync | A separate process using BEVM and the block package. Adds durable state, pool, authenticated Engine API, RPC, networking and sync. On Ethereum it works with an existing consensus client. | Fund only if an operator use case survives an existing-client comparison. Compare with **Geth and Reth**. |
| **BloodVM** · optional native runtime | A venue or issuer that needs deployable, restricted financial programs | A separately versioned guest machine for resources, permissions and bounded execution. Start with a specification and shadow interpreter. Its rules can only enter an explicitly opted-in domain. | A viable result is to keep it permanently off. Compare with **ordinary EVM contracts and a fixed host module**. |

BEVM is the name on the parity kit. Reserve BloodVM for the native project. Use `bevm`, `beth` and `bloodvm` as separate package and feature names. Preserve legacy review IDs. Renaming the library changes neither Ethereum semantics nor chain identity.

**Immediate product bet**  Provide a headless settlement simulator with a receipt verifier. A test venue matches a trade, supplies a policy snapshot, settles two test assets together, and reconciles a deterministic receipt after a retry. Start with a local ordering log and the simplest working EVM stack. In parallel, implement BEVM as a second engine against frozen vectors. Either lane can succeed alone.

### Which component does a trade actually use?

The example below selects one settlement route for a fill. Local execution and external networks have different write authorities. A shadow engine can report disagreements but cannot submit or settle.

```mermaid
flowchart TD
    Orders["Orders and risk limits"] --> Match["Order log and matcher"]
    Match --> Intent["Fill and settlement intent"]
    Policy["Identity and policy snapshot"] --> Intent
    Intent --> Route{"Authoritative route?"}
    Route --> E["EVM contract on an existing chain"]
    Route --> C["Daml workflow on Canton"]
    Route --> Local["Custom ledger coordinator"]
    Local --> VM["REVM or approved BEVM"]
    Local --> Native["Optional BloodVM after G7"]
    VM --> Commit["Single atomic commit"]
    Native --> Commit
    Commit --> Final["Verify route-specific finality"]
    E --> Final
    C --> Final
    Final --> Record["Reconcile receipts and balances"]
    Intent -.-> Replay["Read-only replay and comparison"]
```

Beth can supply the Ethereum execution node on the EVM route. A validity rollup can use the custom coordinator to propose a batch and an existing chain to finalise its commitment. In both cases the designated network decides canonical history.

### What will count as success

1. **For the integrator**  Supply one immutable input bundle to either engine. Compare return data, gas, logs, state changes and roots. Reproduce the first divergence locally.
2. **For the operator**  Explain every rejection and recovery. A retry after a lost acknowledgement has the same economic effect as one instruction. No partially delivered trade survives a failed second leg.
3. **For the infrastructure owner**  Identify who determines order, who validates, who holds the state, who can see it and what event makes a settlement irreversible under the chosen protocol. Budget for proof, data and operational costs.
4. **For the language choice**  Demonstrate a material change in prevention of mistakes, cost of maintaining controls, or execution performance against a strong alternative. Publish negative results.

Do not begin by building a wallet, custom consensus algorithm, exchange UI, bridge, native compiler, full historical sync or prover. Each would obscure the first decision. The trading and identity services are consumers of stable interfaces and can be simulated initially.

## 2. Spend the first ten person-days on decisions

Count total engineering effort, including setup and failed work. Timeboxes are ceilings. A blocked experiment ends with the reproducer, unmet dependency and a decision. S06 and S07 can run alongside the compiler work. No spike obliges the team to build the later phase.

### S01 · Define one trade and its trust boundary · 0.5 days

**Product**  Agree who can issue, move, freeze and finalise each leg of a 100-unit trade. Define throughput, tail latency, privacy, recovery and cost targets before benchmarking.

Save trade.md and signed target sheet. If the registers, users or authority are unknown, limit work to simulation.

### S02 · Rebuild and falsify the harness · 1 day

**Tooling · after S01**  Build pinned Blood and REVM. Verify the EELS archive and freeze one Osaka manifest. Check an altered and a missing result each fail. Rebuild the tiny Blood program twice.

Save lock.json, manifests and negative CI logs. If the compiler or reference build cannot be reproduced, isolate that lane. Preserve failing inputs.

### S03 · Run the same small frame twice · 2 days

**VM · after S02**  Wrap REVM and a minimal Blood interpreter behind the frame protocol. Start with exact-42, short-42 and revert-42. Stretch to CLZ and Prague invalidity. Record all unsupported instructions.

Save paired traces and one replay command. If time runs out, use the REVM adapter for the product and retain Blood as a research branch.

### S04 · Try to break the guarantees · 1.5 days

**Assurance · after S02**  Implement a checkpoint and supplied host in both languages. Try a dropped and a reused checkpoint, a hidden clock, and a wrong rollback with matching valid programs. Record the first detection stage.

Save controls.csv, snippets and diagnostics. If invalid code compiles, narrow the claimed guarantee immediately. No compile-time credit for runtime detection.

### S05 · Measure the cost of a frame · 1 day

**Performance · after S03**  Calibrate the same batch size for both builds. Exercise the tiny paired screen and a separate REVM vs REVM noise check. Retain raw pairs with compiler flags.

Save raw pairs and environment record. If results disagree, debug first. If noisy, keep timing inconclusive. No speed claims from tiny frames.

### S06 · Settle without a new VM · 2 days

**Settlement · after S01**  Use an existing EVM harness with one atomic swap of two test assets. Exercise a failing second leg, expired authority and duplicate settlement. Compare the toy model and sketch a constrained host command.

Save EVM traces, failure matrix and gap list. If ordinary contracts satisfy the target, default to them. If setup stalls, keep the model and record missing evidence.

### S07 · Choose who orders and recovers · 1 day

**Protocol · after S01**  Use two valid proposals consuming the same parent. Walk through a lost sequencer, withheld data and recovery for each credible route. Estimate cost and disclose who can read each field.

Save trust matrix, state diagram and shortlist. Reject any route with no authoritative conflict rule or viable data recovery. Use a local log for further experiments.

### S08 · Decide what gets funded · 1 day

**Technical lead · after S03–S07 reports, including blockers**  Review evidence and unresolved risks. Compare cost of the next milestone to REVM, an existing client, and contract-only settlement. Set owners and the next spend limit.

Save G0 and G1 records, G5 and G6 shortlist. Expire incomplete spikes. Only authorise a bounded retry with new evidence or a changed assumption.

### First review packet

Give the reviewer a clean build command, a deliberately wrong result rejected by CI, one pair of traces, the Rust and Blood examples including valid controls, one successful and one aborted settlement, a competing-parent example, cost and risk by route, and a one-page decision per funded branch. Where evidence is unavailable, mark the corresponding gate open or blocked. Never convert an inconclusive timing into a win.

For S01 write down the named user, current workaround, register of record for each leg, required confidentiality by role, traffic mix, burst rate, p99 time to acknowledgement and to finality, maximum recovery time and data loss, allowable cost per final trade and who operates each component. Use ranges until a sponsor supplies real constraints. A missing business target precludes a deployment decision.

## 3. Sequencing and investment gates

| Stage | Entry and effort ceiling | Build only this much | Exit and next decision |
|---|---|---|---|
| 0 · Discover | Start now, 10 person-days total | S01–S08. Keep toy ledger and execution experiments independent. | G0 and G1. Record a provisional G5/G6 shortlist. |
| 1A · Prove an execution path | G1, next 15 person-days before review | P and a narrow V/J/T path. Reach a signed transfer, a reverted child and a fork boundary. Add a real differential runner. | Re-estimate G2 from working traces. Stop expanding if the toolchain dominates effort. |
| 1B · Prove a market workflow | S01 and S06, next 10 person-days before review | D01–D03 using contracts and a fixed-module comparison. Capture orders, match, reserve, settle, recover and export a receipt. | G5 can close as “no native VM”. Pick at most two routes for F drills. |
| 2 · Earn a library release | After G2, budget in two-week review increments | V/J/C/T, applicable H and Q, official manifests and R01–R05. Deliver one exact fork profile and a host integration example. | G3. Maintain REVM alongside BEVM for independent comparison. |
| 3 · Choose a ledger | After route shortlist, one bounded prototype per finalist | Implement the chosen adapter and recovery drill, price proof and data costs if applicable. Exercise F01–F05 to the extent claimed. | G6. Can finish before G3. No need for Beth to run the simulator or a contract settlement pilot. |
| 4A · Optional client | G3, then B01–B07 offline before G4 | Only after G4 add N01–N10 in order of durable import, Engine interoperability, RPC, pool, peers and sync. | Separate node release. Recheck current forks and shadow the intended network. |
| 4B · Optional native execution | G5 for research. G6 before authority. | D04–D08. Start with one restricted transfer instruction family. Replay read-only before any pilot writes. | G7. Can use an existing EVM engine. Independent of Beth. |
| 5 · Named pilot and release | Approved configuration only | Test assets first. Exercise governance, recovery, load and upgrade paths. | G8 for that exact profile. Any new enabled component reopens its gates. |

Effort figures set review dates in units of work. Re-estimate overall delivery only after the first working slices. After each timebox report remaining unsupported cases by risk class, engineering effort spent, dependencies and a range for the next milestone. Stop if the next decision cannot be made cheaper by building more.

### Decision register

All approvals require dated evidence, an accountable owner and an independent reviewer. Use `evidence/decision.template.md`. Allowed decisions are **go**, **hold**, **stop** and **reopen**. A gate for an unused branch stays out of the release scope with a written reason. The gate numbers identify decisions. Teams can progress on independent branches in parallel.

| Decision and owner | Depends on | Approve when | If it fails |
| --- | --- | --- | --- |
| **G0 · Trust the measurements** (QA lead) | S01–S02 | Immutable pins, clean rebuilds, archive inventory reconciled, deliberate mismatch and omission fail CI. Targets agreed. | Quarantine affected runs and repair the harness before scoring. |
| **G1 · Fund a BEVM slice** (VM lead) | G0, S03–S05, S08 | Three matching frame traces, bounded compiler risks and one repeatable advantage worth testing against idiomatic Rust. Cost screen recorded or explicitly inconclusive. | Embed REVM. Keep a small Blood lab only if a named blocker can be retested. |
| **G2 · Expand execution coverage** (Execution lead) | G1, P01–P05, relevant V/J/T | 235 smoke cases and a pinned signed transfer pass. CLZ fork boundary, nested revert and invalid transaction match independent expectations. One root discrepancy is a stop. | Reproduce and reduce failures. Freeze feature expansion. |
| **G3 · Adopt BEVM as an embedded engine** (Performance + assurance) | G2, V/J/C/T, H01, Q01–Q05, R01–R05 | All advertised transaction and state fixtures pass. Reproduced assurance or performance advantage meets the published adoption rule. Release profile and exclusions named. | Keep REVM as the default. BEVM can remain a differential oracle for covered cases. |
| **G4 · Build Beth** (Client lead + product) | G3, B01–B07 and an explicit operator need | Offline block parity and replay for the intended profile, maintained fork calendar, concrete need for independent payload or sync control and funded operations. | Use an existing client through supported APIs. Keep BEVM independently usable. |
| **G5 · Fund native semantics** (Settlement + assurance) | S06, D01–D03 | A named workflow fails an agreed hard requirement with contracts and a restricted host module. A portable, metered third-party program is necessary and a sponsor funds its audit. | Ship contracts or a fixed module. No custom ISA. Review only on new requirements. |
| **G6 · Select one trust model** (Protocol + operators) | S07, F01–F05 assessment and chosen-route drill | Owner for each register, finality predicate, fault assumptions, confidentiality map, data recovery and cost targets pass. Two conflicts cannot both settle. | Remain in simulation. Change the route or the trust assumptions explicitly. |
| **G7 · Permit BloodVM writes in a private pilot** (Security + settlement) | G5, G6, D04–D08, G3 if BEVM is used | Independent replay and a read-only shadow meet native criteria. Atomicity, resource safety, metering, crash and upgrade drills pass. Reviewers authorise a capped activation at a fixed epoch. | Keep BloodVM disabled. Use an approved simpler path for new trades. Preserve the historical reader. |
| **G8 · Promote a named deployment** (Release board) | All gates applicable to this build, including G6 for ledger deployments | Independent review, reproducible binaries, release suites, shadow and recovery thresholds, key governance, live monitoring and incident ownership pass. Beth needs G4 plus N and relevant H. Native needs G7. | No live value. Continue shadow operation or suspend intake. Record next review. |

**Examples of valid endings**  An ordinary contract on an existing ledger with REVM in the simulator needs G0, G6 and G8 plus D01–D02 and its own reviewed contract evidence. It can close G1 and G5 as stop. A standalone BEVM release needs G0–G3 and applicable G8 engineering checks, with no claim to finality and no G6 requirement for an offline library. A Beth release adds block parity, G4, network-specific G6 and client suites. A custom ledger with BloodVM always needs G5–G7 and G8. Its choice of EVM engine determines whether G3 applies.

**Reopen rules**  A compiler or dependency change invalidates affected measurements and control evidence. A changed fork, VM version, finality provider, state layout, proof circuit or verifier, economic policy or trust boundary invalidates the corresponding approval. Freeze the old inputs and versioned readers before migrating. A product sponsor can reduce scope, never waive a known conflicting state root.

## 4. The vertically integrated design

A single order can have many fills. Each fill has one settlement identity and one designated authority for each asset. A ledger selection is part of the product configuration. A second engine may observe the command but may never submit a second transfer.

| Boundary | Input and output | Authority and recovery |
|---|---|---|
| Identity and policy | A participant, instrument and action give a versioned permission or rejection, expiry and evidence reference. | Keep personal data off shared execution paths. Pin a policy root and revocation state. Recheck eligibility at the agreed commit boundary. |
| Order entry and risk | Authenticated orders, cancels and credit limits give accepted or rejected order events. | Deduplicate per participant and client ID. Persist reservations before advertising guaranteed capacity. Reconcile open exposure after restart. |
| Sequencing and matching | Sequence numbers and deterministic matching rules give fills with stable IDs and prices. | Record time priority, cancels, ties and auction transitions explicitly. The match log orders trades. The settlement ledger still decides which transfers commit. |
| Clearing and reservation | Fills give obligations, locks and expiry or a failed reservation. | Start gross, one fill at a time. Add netting only with an explicit netting cycle, default policy and conservation tests. A match alone never moves settled balances. |
| Settlement router | Authenticated intent plus expected parent and policy give a staged transition or rejection. | Select exactly one authoritative route per instrument pair. Disallow dynamic fallback after submission. |
| Execution and storage | Ordered commands, immutable context and pre-state give changes, receipts and a candidate root. | A single commit authority publishes the canonical transition. External ledger adapters track evidence and reconcile. An observer has no write credentials. |
| Finality and evidence | A committed reference and route-specific evidence advance a receipt through explicit states. | Distinguish received, ordered, executed, committed, finalised and reconciled. Carry rejected, expired, disputed and pending states. Expose reversible events before finality. |
| Reporting and audit | A durable outbox emits versioned receipts, corrections and checkpoints. | Idempotent consumers rebuild read models from the log. Keep permissions for audit views distinct from public receipts. |

**Proposed interfaces**  Version and test each wire format before optimising in-process calls. Start with a CLI or process boundary for reproducibility. Move to a library interface only after profiles and failure handling are stable.

- `execute_frame(rules, message, context, host) → frame_result`. Host reads are supplied and deterministic. A missing read, I/O failure or engine crash stops the run. It cannot be converted into a valid EVM outcome.
- `apply_tx(rules, signed_bytes, pre_state) → rejected | accepted(receipt, diff)`. Keep transaction checks outside the frame. `apply_block` owns ordered transactions, system operations and header commitments. The caller owns persistence.
- `prepare(intent, pinned_view) → proposed_changes | rejection`. Carry domain and chain, version, participant authorisations, unique client nonce, trade and fill IDs, asset IDs, integer quantities and scale, counterparty, policy reference, expiry and expected parent. Sign a canonical encoding with explicit domain separation. Reject unknown fields that change meaning.
- `commit(parent, sequence, proposed_changes) → commit_ref`. Require an atomic parent/version check for a local ledger. Use the authoritative network's corresponding transaction on external routes. Atomically record deduplication and a durable outbox with a local commit. Resolve uncertain responses by querying the original command.
- `observe(commit_ref) → status, evidence, recovery_cursor`. Bind chain or synchronizer identity, rule version, transaction and resulting root or ledger event, key and authority epochs and disposition. Never release an external asset on a preconfirmation.

### Worked trade and failure cases

The seller starts with 100 units. The buyer has 100,000 pence. At £10 per unit, a successful gross delivery-versus-payment (DvP) leaves the buyer with 100 units and the seller with 100,000 pence. Ignore fees in this example. In a real fixture separate fees, rounding and mint or burn permissions by asset. Use integer units and checked arithmetic.

| Injection | Required observation |
|---|---|
| A transfer of cash fails after the securities leg was staged | No economic movement, released or correctly retained reservations, no success event. For a valid reverting Ethereum transaction the protocol nonce and gas effects still apply. |
| An eligibility grant expires after the match | Evaluate the declared policy snapshot and expiry rule at settlement. Reject or reauthorise before commit. Keep a reason and a trace. |
| Two trades compete for the same 100 units | At most one commits. The loser sees stale state or insufficient free balance. A valid proof of either individual proposal cannot authorise both. |
| The commit succeeds but the response is lost | A retry with the same ID and payload returns the recorded disposition. A reused ID with altered terms is a conflict. |
| A process crashes before durable commit or the sequencer changes | Restore from a checkpoint, replay the ordered log, fence the old writer, check roots, rebuild the outbox, then reopen intake. |
| External cash is pending when the security lock expires | Reconcile both registers and apply the agreed recovery procedure. A local timeout alone does not prove the other ledger failed. Escalate uncertain outcomes. |

The kit's `tools/settlement_model.py` checks 10,000 four-command sequences over a small fixed alphabet. It illustrates conservation, idempotence and why the parent conflict check matters. It omits real signatures, distributed faults, actual proof verification, fees and the implementation of storage. Extend with independent model-based tests before claiming those properties.

## 5. BloodVM has to earn its place

There are three different ways to use Blood. Writing the Ethereum interpreter in Blood helps the people maintaining BEVM. Writing a trusted policy module in Blood can simplify the infrastructure. Letting an issuer deploy a program that runs under BloodVM introduces a new protocol. Only the last option requires a new guest runtime.

| Option | Fit | Decision |
|---|---|---|
| Standard EVM contracts | Existing ERC-style assets, compatible tooling, atomic DvP on one ledger, issuer allowlists and settlement instructions | Default. Reuse custody, wallets and integrations. Measure against actual policies, costs and observer visibility. |
| Restricted host module | The operator controls all program updates and needs one fixed transition such as reservation or eligibility evaluation | Use a typed function over a pinned view. It may propose a command for an existing contract. If the host enforces new consensus rules, define a separate network profile and version the module. |
| BloodVM sidecar | Partners need to supply untrusted financial programs with bounded rights | Only after G5. Validate a tiny program offline, run it without authority and compare with the contract or model. Never give it signing keys or private database access. |
| BloodVM with state authority | Native resources or capability restrictions are required at the protocol boundary and the shadow implementation meets its gates | Only after G7 on a named private profile. Keep Ethereum mode free of custom opcodes, precompiles, receipts or root changes. |

**An example that could justify G5**  Two independent issuers must upload their own settlement policies. The operator cannot manually approve unrestricted code. A hard requirement is to reject, before admission, any program that could duplicate a claim, access another issuer's namespace or call an unbounded external service. First try a declarative policy language, normal contracts with an allowlisted interpreter and a fixed command module. If one works within the agreed exposure and operational budget, stop. If only a constrained programmable runtime meets the requirement, prototype the smallest such runtime. A language preference or faster microbenchmark alone never opens G5.

### Native implementation ladder

1. **Specify the guest independently of the compiler.** Choose a canonical, versioned bytecode or typed intermediate representation. Begin with checked integer arithmetic, explicit resources, scoped transfer authority, predicates, branching and bounded calls. Prohibit ambient I/O, clocks, floating point, native pointers and unmetered loops. Defer general Blood source support. A restricted Blood front end is optional.
2. **Make every input untrusted.** Validate bytecode structure, control flow, bounds, resource types, moves, borrows, capability scopes and return paths. Check runtime ownership across storage, serialisation, re-entry and restart. Source-level linearity cannot protect against a hand-built guest program. Use explicit, deterministic fuel, memory, call-depth and output caps. A host watchdog failure is an infrastructure fault.
3. **Replay as an observer.** Consume the exact same ordered business intents. Compare per-asset balances, outstanding obligations, rights, rejection reasons, policy version and event sequence against a simple independent model. Map semantic equivalents explicitly. Different ledger formats need not share gas or roots. Each implementation must reproduce its **own** exact roots.
4. **Integrate via a narrow message.** The EVM side emits or receives a versioned intent through an approved interface. Validate domain, module hash, caller, rights, limits, nonce and expiry again at the receiving boundary. Disallow recursive VM calls in v1. Reject unknown message versions. Price work separately from Ethereum gas. Filter public receipts to avoid exposing identity data.
5. **Choose one commit design.** On one custom ledger, the coordinator stages EVM and native changes in isolated namespaces over one parent. Track both subroots, ordered messages, receipts and rules under a versioned outer commitment. Validate invariants and atomically persist the accepted changes, message consumption and outbox. On any rejected business leg discard both economic changes. Apply only explicit protocol fees. An embedded block executor alone cannot add these semantics to Ethereum.
6. **Handle external domains asynchronously.** If either ledger finalises independently, a coordinator cannot make two commits atomic by writing a shared receipt. Use reservation, prepare, confirm, release or dispute with durable idempotent messages. Specify who bears risk during partial completion. Prefer a single authoritative ledger for both legs when strict DvP is mandatory.
7. **Cut over by version.** Gate the pilot behind a chain-specific configuration with `native_mode = off | shadow | pilot`. Set the activation epoch, allowed programs, participants, value limits and kill switch in governance. Rehearse replay through the boundary. After finality, pause new commands and use explicitly authorised corrections. Keep old VM readers. Never silently change engines or rewrite accepted history.

**Proposed G7 minimum**  Independently review the verifier and resource model. Run every mandatory negative case and every retained regression, two architectures, at least 100,000 generated command sequences and 30 consecutive shadow days including one peak-load rehearsal. Require zero unexplained economic differences, invariant failures, duplicated writes, leaked authorities or unauthorised disclosures. Rebuild balances, open locks, outbox and roots after every injected crash. Pre-approve an exit procedure. Begin with capped test assets only.

## 6. Ordering, consensus, proof and settlement

**Recommendation**  Start with a single recoverable writer for the lab. Use an existing Ethereum-compatible ledger for the first independent contract demonstration. If the objective is to avoid operating a validator network, first check whether direct settlement on an existing chain is sufficient. If batching is justified, evaluate a validity rollup with data published to that chain. Prioritise Canton when the decisive need is private workflows between institutions that already use it. Select consortium BFT when members require direct control of shared order and can operate independent validators.

A zero-knowledge (ZK) proof can establish that a well-defined statement is true without revealing the entire witness. A validity proof can attest to a transition. A proof of eligibility has a narrower statement about the holder, policy and time. Neither one alone selects the canonical history. Two different spends of the same asset can each satisfy a valid transition from the same parent. The authoritative ledger must accept at most one successor.

| Route | Ordering and finality | Data, trust and integration | Cheapest decision test |
|---|---|---|---|
| Local sequencer | One fenced writer orders a durable log. An acknowledged local commit depends on that operator and its storage. | Cheap deterministic lab. Keep a write-ahead log, snapshots and off-host backups. No Byzantine resilience. | Kill at commit and before reply. Restore and retry with the same ID. Attempt a write from the stale leader. |
| Ethereum or an existing EVM network | The network selects canonical blocks. On Ethereum follow consensus-client fork choice and the finalised checkpoint covering the receipt. | Deploy contracts through an existing client. Beth is optional. Public transaction metadata and availability costs matter. Other networks require their own finality rule. | Reorg an included trade before finality. Check removed logs, receipt status and delayed release. |
| Validity rollup settling on Ethereum | A sequencer proposes batches. A settlement contract checks the proof, domain, current parent and next sequence. The base chain orders competing submissions and finalises the accepted commitment. | Can avoid running a separate BFT committee. Publish enough data for independent reconstruction. Price the prover, verifier, data, forced transactions, exits and upgrade controls. | Submit two competing successors, delay the prover, remove the sequencer, rebuild state from published data and exercise the escape path. |
| Validium-style availability | Proof and settlement contract still anchor accepted state. Data resides outside the base chain. | Lower publication can add a committee or operator availability assumption. Data withholding can stop reconstruction or exits. Specify access rights, redundancy and retention. | Withhold an operator's copy and show an independent user can still reconstruct or exit under the declared fault model. |
| Consortium BFT, e.g. CometBFT | A validator set orders blocks. For a CometBFT-style decision require more than two thirds of voting power to precommit a block. | Application handles deterministic state and access. Define membership, key rotation and validator visibility. BFT alone supplies no transaction confidentiality. | With four equal weights, show three can form quorum, two cannot, then restore and replay. Test changes of membership and network partitions. |
| Canton / Daml | Participants validate their relevant views. A synchronizer sequences protocol traffic and mediators coordinate confirmation. Consume a successful ledger update under the selected synchronizer's guarantees. | Integrate as a participant application via Ledger API. Model parties, rights, disclosures and both asset legs in one Daml transaction where possible. Treat the synchronizer as part of the Canton protocol. BEVM would require a separate integration. | Create a private two-party DvP plus authorised observer. Verify visible fields, rejection and timeout. If an asset remains external, demonstrate the real reconciliation gap. |

### Proof route acceptance contract

- **Statement**  Bind domain and chain, rule and verifier versions, prior root, next batch index, ordered transaction commitment, relevant policy root, new root and withdrawals or message commitment. Require authenticated inputs and consume each authorisation once. A proof of one VM does not cover a second VM, the matcher or a bridge. Specify which checks still run outside the proof.
- **Canonical acceptance**  Atomically check the currently accepted root and next index, verify the proof and bind data to that exact batch. Advance once. Reject stale parents even if their proofs are otherwise valid. Treat sequencer confirmations as provisional. Track base-chain reorgs and wait for the configured finality predicate.
- **Availability and liveness**  Test independent retrieval, replay, snapshot retention, forced inclusion or exit, prover failure and censorship. Keep recovery instructions and time bounds. Publishing commitments alone cannot restore data. Zero knowledge alone need not hide the data or metadata published for availability.
- **Cost**  Measure batches of 1, 10, 100 and 1,000 trades where feasible. Record witness time, proof time and memory, verification cost, published bytes, queue delay and time to a usable final receipt. Divide total execution, proving, data, settlement and operational cost by successful final trades, including failed batch overhead. Compare with direct contract settlement.
- **Cheap experiment before a prover**  Test the parent and index guard with a labelled stub verifier. It validates only control flow. Then run an existing proof system on one bounded transition and benchmark proof and public-input binding. Do not build a bespoke prover in discovery. If privacy or economics fail, return to the simpler route.

**Finality is route-specific.** Store a stable reference to the authoritative ledger evidence, its verification rule and the state of both legs. Protocol finality does not by itself decide legal settlement finality or which register conveys title. Resolve those questions separately before a value-bearing deployment.

Technical references are the [Ethereum node architecture](https://ethereum.org/en/developers/docs/nodes-and-clients/node-architecture/), [Engine API](https://github.com/ethereum/execution-apis/tree/main/src/engine), [validity rollups](https://ethereum.org/en/developers/docs/scaling/zk-rollups/), [data availability](https://ethereum.org/en/developers/docs/data-availability/), [validium](https://ethereum.org/en/developers/docs/scaling/validium/), [CometBFT consensus](https://github.com/cometbft/cometbft/blob/main/spec/consensus/consensus.md), [Canton Global Synchronizer](https://docs.canton.network/overview/understand/global-synchronizer), [Canton BFT orderer](https://docs.canton.network/global-synchronizer/extension-synchronizers/bft-orderer) and [Canton protocol overview](https://archived.docs.digitalasset.com/overview/3.4/explanations/canton/protocol.html). Pin the chosen product versions and deployment parameters before the drill.

## 7. Measure what Blood changes

Separate three questions. **Engine performance** asks whether BEVM executes the same Ethereum work at acceptable cost. **Language assurance** asks whether a maintainer makes fewer mistakes or catches them earlier at comparable effort. **Product value** asks whether a new runtime enables a requirement that simpler components fail. No answer substitutes for either of the others.

The most promising hypothesis is the combination of declared services, explicit failure handling, linear consumption and replayable differential testing. For example, make a child-call checkpoint a linear value that must be committed or discarded. Require a declared service for all state reads. Under test, provide a replay service that refuses unknown reads. Insert a missing rollback, an undeclared clock and a wrong checkpoint deliberately. Test whether the compiler rejects each of the first two. Discarding the wrong checkpoint can satisfy the type checker and still produce the wrong state. That is why the independent trace and root oracle remains mandatory.

Blood is pre-alpha. Its [security policy](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/.github/SECURITY.md) documents limitations in ownership checking. Treat foreign code, the compiler and all effect providers as trusted boundaries under review. Use established, reviewed backends for protocol cryptography. `requires` and `ensures` can check runtime conditions. A bounded model or sampled run only supports its stated scope. `@budget` can trap and affect optimisation. It cannot assign Ethereum gas or authorise a state transition.

### Control experiments

### L01 · Declared dependencies

- **Blood**  needs, provide, explicit effect or failure surface.
- **Rust control**  Narrow Host trait, private constructors, disallowed APIs and a sandbox.
- **Paired change**  Add an undeclared clock or network read directly and through a helper. Valid twin uses supplied block time.
- **Evidence**  Compiler vs lint vs sandbox. Test a native escape separately. Never infer full determinism.

### L02 · One-use checkpoints

- **Blood**  Linear token consumed by commit or discard.
- **Rust control**  Non-Clone move-only token, typestate, must_use and rollback on Drop.
- **Paired change**  Reuse a token, drop it on early return, then explicitly close both branches.
- **Evidence**  Record which uses fail compilation and which safely unwind. Include forgotten closure and panic paths.

### L03 · Host failure isolation

- **Blood**  Declared fails and exhaustive handling.
- **Rust control**  Result, exhaustive match and typed errors.
- **Paired change**  Replace missing state with zero, swallow a host fault or turn it into an EVM revert. Valid twin bubbles the fault.
- **Evidence**  Distinguish missing handling from deliberately wrong handling. Compare the resulting root and classified error.

### L04 · Conservation and rollback

- **Blood**  requires / ensures in checked builds plus verify.compare and bounded models.
- **Rust control**  Assertions plus proptest and Kani over identical bounds.
- **Paired change**  Leak a reverted log, restore the wrong parent or credit twice. Valid twin conserves balances.
- **Evidence**  Report runtime checks, shrunk witness, bound, seed and time. Classify exhaustive, bounded and sampled runs separately.

### L05 · Resource predictability

- **Blood**  @budget on a chosen path, allocation counters and timing with the guard off and on.
- **Rust control**  Explicit gas checks, allocation instrumentation and a matching watchdog.
- **Paired change**  Add an allocation or extra loop to the metered path. Control changes only input data.
- **Evidence**  Compare detection, inlining, p99 and peak bytes. Keep Ethereum gas exactly equal in every build.

### L06 · Change cost

- **Blood**  Inject a second state service and trace handler through declared interfaces.
- **Rust control**  REVM database interface, inspector and equivalent Rust wrapper.
- **Paired change**  Add a fork rule, replay reader and trace sink in counterbalanced order. Replay identical failures.
- **Evidence**  Count review hours, touched modules, escapes, missed mutants and instrumentation cost. Separate wrapper edits from engine edits.

For L01–L05 build at least four distinct negative mutations per family and one passing twin per mutation. Freeze the case set before opening results. Share requirements, traces and tests with an experienced Rust reviewer. Use Rust ownership, a narrow host API, typestate, RAII, lints, property testing and a bounded checker where appropriate. Give both designs equal time to implement equivalent checks. Apply one mutation at a time. Record whether the control prevents bad state, discovers it or misses it. A safe automatic rollback deserves safety credit even where explicit closure was the intended coding convention.

**Record the earliest detection**  compiler, required lint, bytecode verifier, runtime contract, differential test, bounded exploration, reviewer or escaped. Tag separately whether normal execution remained safe, which invalid paths escaped and whether a valid twin failed. Keep case IDs, compiler and diagnostics, seeds and bounds, time to reduce, review time and all helper code. Do not treat several variants of one defect as independent classes. Run L06 with matched maintainers in opposite task orders and disclose experience bias. An implementation that wins only against unidiomatic Rust fails the comparison.

See the pinned Blood guides for [effects](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/docs/guide/effects.md), [ownership](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/docs/guide/ownership.md), [verification](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/docs/guide/testing.md) and [budgets](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/docs/guide/perf.md). Review the [REVM architecture](https://bluealloy.github.io/revm/architecture.html), [REVM crate manifest](https://github.com/bluealloy/revm/blob/v120/crates/revm/Cargo.toml) and [Rust Kani guide](https://model-checking.github.io/kani/getting-started.html).

## 8. REVM benchmark and adoption rule

### Freeze the inputs

| Component | Revision | Role |
| --- | --- | --- |
| Blood | [v0.0.21 · 37743b769c9a](https://github.com/anomalyco/blood/tree/37743b769c9addf5c6ed0357caede6d6e8979992) | Compiler and language experiments |
| REVM | [v120 · 6b2e655b91f2](https://github.com/bluealloy/revm/tree/6b2e655b91f21c3a21770bed78def5b379ed1d17) | Rust engine comparison, revm crate 43.0.3 |
| Geth | [v1.17.12 · d3ba1c855165](https://github.com/ethereum/go-ethereum/tree/d3ba1c855165511672968a391c4b51dbfc8db3a0) | Independent transition and node comparison |
| Reth | [v2.12.1 · 749867fecaaf](https://github.com/paradigmxyz/reth/tree/749867fecaafa39bdc1b176976df0cee2c8f8f37) | Client-level comparison only |
| EELS | [tests@v21.0.3 · 391d8a05d5cb](https://github.com/ethereum/execution-specs/releases/tag/tests%40v21.0.3) | Pinned fixtures, instructions and expected outcomes |

The dated snapshot is a starting point. Verify checkout identity, dependencies, lockfiles and enabled features on day one. Pin the actual BEVM implementation, adapters, compilers, standard libraries, allocator, crypto backends, toolchain flags, operating system, kernel, CPU, memory topology and frequency policy. Record debug checks, link-time optimisation, instruction-set extensions, tracing and caches. Keep two builds when needed, a matched configuration and each project's realistic optimised configuration. Label and report both.

**Use Osaka for a repeatable comparison.** For chain replay include the real chain configuration and the applicable blob parameter schedule, including BPO1 and BPO2 boundaries. Keep a separately pinned forward lane. [Geth v1.17.12](https://github.com/ethereum/go-ethereum/releases/tag/v1.17.12) schedules Amsterdam on Ethereum mainnet for 26 January 2027 at 14:40:23 UTC. The activation date remains prospective. Reconfirm network and consensus configurations, fixtures and EIPs before shipping. Explicitly select the fork in benchmarks. Do not use an implicit development-network default. Re-pin for the intended live profile. See [protocol history](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/specs/protocol_history.md), [Fusaka](https://eips.ethereum.org/EIPS/eip-7607) and [Glamsterdam](https://eips.ethereum.org/EIPS/eip-7773).

### Workloads and comparison boundaries

| Level | Pinned workloads | Measurement and acceptance |
|---|---|---|
| M0 · Frame | Exact gas, one short, revert, CLZ, wraparound, memory rounding, jump into PUSH data and deep stack | Timed in-process batches. Compare frame outcome, bytes and remaining gas. A screening tool for overhead only. |
| M1 · VM core | Arithmetic, memory growth, copy, branching, cold and warm SLOAD/SSTORE, CALL/CREATE, nested revert, transient storage and logs | Same prepared code, host and immutable state. Record ns per operation, cycles, allocation counts and checkpoint depth. Disclose analysis and code-cache work. |
| M2 · Transaction | Signed ETH transfer, token transfer, storage-heavy swap, successful and aborted DvP, invalid signature and out-of-gas | Identical raw transaction, caller state, rules and environment. Include validation and settlement. Report success and failures separately, gas, refunds, receipt, deltas and state root where computed. |
| M3 · Block | Frozen contiguous ranges plus stratified full, sparse, precompile-heavy, contract-creation and failure-heavy blocks | Reproduce the canonical outputs first. Measure in-memory execution separately from trie computation, database reads and durable writes. Use the same backing implementation or publish the confounder. |
| M4 · Deployment | Steady and burst trade flow, invalid instructions, stalled proof, recovery, replay, policy changes and observer load | Measure queue delay, end-to-end p50/p95/p99, sustained throughput, peak memory, cost per final trade and recovery time. Compare Beth with like-for-like nodes, BloodVM with DvP alternatives. |

Freeze workload weights and acceptance limits at S01. Suggested G3 primary endpoint is elapsed time per matched transaction on a fixed M2 corpus with an equal number of transfers, token operations, swaps and DvP cases, successful and aborted DvP split equally. Keep invalid traffic and worst-case tests separate. For block-level adoption apply equivalent checks on M3. Use at least 10,000 individual events per tail estimate per workload and capture individual latencies rather than inferring tails from batch averages. Report gas per second alongside throughput for equivalent valid inputs. Do not compare gas across forks as if it were fixed work.

### Measurement discipline

1. Preflight all expected outputs against pinned fixtures or separately reviewed golden traces. Recheck each batch and validate every variant. A mismatch invalidates the comparison. REVM is a competitor and a diagnostic witness. EELS expectations and independent Geth runs decide what to investigate.
2. Calibrate a common iteration count to give at least 50 ms per timed batch for the faster engine. Use one isolated core for single-threaded work. Warm the same code and data. Run a separate cold-cache profile. Alternate AB and BA with at least 30 pairs per case and machine. Use a separate load generator for service latency.
3. Compare REVM with itself first. Demand a paired median ratio interval inside 0.95–1.05. If unstable, fix frequency, scheduler or thermal issues and rerun. Never silently drop an outlier. Keep build, input and hardware hashes and all attempts. Repeat from a clean build on x86-64 and arm64.
4. Treat A as BEVM and B as REVM. Report the median of paired elapsed-time ratios A/B and a 95% bootstrap interval resampling whole matched batches. Lower is faster. Predefine one primary comparison and publish every cohort. Report wall-clock startup separately. Resample independent runs or block ranges for correlated macro data.
5. Account for FFI, serialisation, provider dispatch and safety checks. Run matched backends to compare engines, then production settings to compare user costs. Trace-disabled and trace-enabled runs are separate. Compare the same implementation with each optional control enabled and disabled where safe in the lab. An A/B engine timing cannot attribute a result to the language.

### G3 decision rule to preregister

Use these proposed limits until an explicit target sheet supersedes them **before** measurement. Apply on both architectures. One unresolved divergence, unsupported in-scope fixture, unexplained compiler failure or failed safety invariant blocks adoption irrespective of speed.

| Test | Proposed rule |
|---|---|
| Mandatory fit | Pass all parity requirements for the named profile, no open critical issues, agreed service budgets met. For every mandatory M2 cohort and relevant M3 cohort, p99 time and peak resident memory each at most 1.20× REVM. No case with an unbounded resource failure. |
| Performance route | Upper 95% bound for the primary time ratio at most 0.90. No regression in required assurance outcomes. Require the pre-agreed operational and maintenance cost budget. |
| Assurance route | Upper 95% bound at most 1.15. Blood prevents or detects faults earlier in at least two independent predeclared defect families on all their validly constructed mutants, with no loss in another required family and zero valid-twin rejections. Require no greater median engineering effort on matched L06 tasks. |
| Neither route or uncertain result | Retain REVM as the primary engine. Record what would change the decision. Only repeat against a new compiler, implementation improvement or changed workload with a newly frozen plan. |

Passing mandatory fit and either route supports **embedded** adoption. It does not demonstrate that Blood can uniquely deliver any feature. G4 and G5 remain separate product decisions. Record trade-offs such as dependency maturity, audit talent, maintenance staffing and operational risk even on a pass.

## 9. Delivery, ownership and release

### First pull requests

1. **Freeze the comparator.** Commit S01, the dependency lock, a verified EELS manifest and failure-injection CI. Expose separate `revm-frame` and `bevm-frame` entry points. Build a one-command replay and retain unsupported results. Keep expectations outside the adapters.
2. **Execute and explain one frame.** Execute `0x602a5f5260205ff3` with empty stack and memory. Expect a 32-byte word ending in `2a`, 16 gas used and zero left. At 15 gas expect an exceptional halt. Change the last byte to `fd` for a revert with data. Collect S04 control diagnostics alongside.
3. **Settle one fill independently.** Commit a contract-only DvP fixture and receipt decoder. Reproduce the failed second leg, stale parent and lost reply. Keep both service and canonical write permissions away from shadow engines.
4. **Prove a fork change.** Add `CLZ` at `0x1e`. Test zero, high bit, underflow, exact and insufficient gas and Prague invalidity. Refer to [EELS CLZ cases](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7939_count_leading_zeros/test_count_leading_zeros.py). Count upstream passes only after the appropriate consumer runs.
5. **Reach a real transaction.** After G1, compare a signed transfer with the expected sender, nonce, balance changes, fees, logs and root. Add nested failure and rollback, a precompile and a malformed transaction before expanding breadth.

### Change and incident policy

- Every PR runs harness tests, development vectors, changed control cases and historical regressions. Nightly run supported frozen manifests, model tests, differential replay and resource canaries. A scheduled build tracks the next network change in isolation.
- For release, archive exact source and dependency revisions, binary hashes, commands, flags, manifests, case-level results, raw paired measurements, reviewer decisions, supported profile and exclusions. Store sensitive operator data separately. A change of test denominator needs explicit review.
- The protocol lead owns rule pins and differential triage. The performance lead owns independent repeats. The settlement lead owns rights and reconciliation. The operator owns keys, fencing, recovery and monitoring. An independent reviewer signs off critical execution, native and verifier paths.
- G8 requires a deployment-specific threat model and review, closed critical findings, justified residual risks, stable release rehearsals, key rotation, backups and restore within S01 targets, and an owned incident runbook. Require at least 30 clean shadow days for a live deployment, including restart, upgrade, reorg or quorum-loss exercises as applicable. An offline library instead needs reproducible release builds and downstream replay. Never interpret research controls as clearance to custody value.
- Alert on divergent roots or receipts, delayed finality, missing data, proof backlog, stale policy, outbox lag and unbalanced or duplicated settlements. On a material discrepancy halt affected intake, preserve both traces, reconcile pending IDs, identify the last common state and obtain approval before resuming. Never replace the live engine on an uncertain transaction.

### Repository boundaries

| Package | Responsibility | Interface to test |
|---|---|---|
| `eth.types` and `eth.rules` | Words, addresses, byte encodings, chain schedule and immutable fork rules | Input bytes and chain context → typed values or explicit decoding errors |
| `bevm` | Interpreter, frame stack, gas, call lifecycle and opcode table | Message + block/tx context + host + rules → success, revert or exceptional halt, remaining gas and bytes |
| `eth.state` | Read-only parent state, transaction overlay and nested checkpoints | Commit or unwind a frame. Consume each checkpoint once. Keep transaction-wide effects outside the child rollback boundary |
| `eth.precompiles` | Fork-specific dispatch, input validation, fees and vetted native backends | Address + bytes + gas → exact call result. Model unavailable dependencies as unsupported |
| `eth.transition` | Signature checks, validity, upfront costs, execution, settlement and receipts | Signed bytes + parent state → rejected transaction or accepted result and state changes |
| `eth.trie` and `eth.block` | Commitments, system calls, ordered block processing and validation | Parent + block → verified roots and changes or reason for rejection |
| `tools` | Local frame adapter, fixture runners, traces and differential comparison | Inputs are provided separately from oracle outputs |
| `beth` | Storage, pool, RPC, Engine API, peer transport, sync and operations | Import and produce payloads, follow a consensus client and recover across restarts |
| `settlement` | Versioned trade intents, reservation state and one commit path | Authorisation, conservation, idempotence and recovery |
| `bloodvm` | Optional verifier, interpreter and resource storage | Verify program, meter execution, stage a typed change or reject |
| `finality` | Route adapters and evidence verification | Track canonical inclusion, finality, reversal and independent reconstruction |

Use Blood's explicit service dependencies to keep ambient time, network access and mutable storage out of the VM. Supply block time, hashes and balances as inputs. A missing host read is a harness or infrastructure error. Never coerce it to zero balance or a protocol rejection. Bind established cryptographic libraries and test their input/output conventions. Blood's [security policy](https://github.com/anomalyco/blood/blob/37743b769c9addf5c6ed0357caede6d6e8979992/.github/SECURITY.md) documents pre-alpha ownership and cryptography limitations.

## 10. Ethereum parity claims and release denominators

| Claim | Minimum evidence |
|---|---|
| Frame prototype | All 235 local smoke vectors pass. Test all stack boundaries, every active handler, every invalid byte, gas boundaries and output. The smoke set covers selected operations only. |
| Osaka VM | Add rollback, call, creation, log and gas invariants, all 18 precompiles and differential frame or trace checks. Use the transaction layer below to validate VM behaviour in context. |
| Osaka transaction execution | Every indexed Osaka `transaction_test` and `state_test` passes, with all variants and expected invalid cases checked. Record exact selected counts. |
| Osaka block import | Every matching `blockchain_test` passes. Add BPO, transition and canonical replay evidence for any broader chain claim. |
| Historical execution | Separate reports for each supported fork and transition. For genesis replay include the historical header, reward and state rules for that chain. |
| Networked execution client | Engine, Engine X, wire, reorg, sync and RPC tests plus producer, peer, persistence, operational and consensus-client interoperability evidence. A standalone VM cannot satisfy this scope. |
| Production readiness | Review the toolchain and dependencies, reproduce across targets, validate recovery and upgrades, run a shadow node and resolve every unexplained divergence. Test counts alone cannot establish readiness. |

### Official release inventory

The [pinned release](https://github.com/ethereum/execution-specs/releases/tag/tests%40v21.0.3) reports **357,032 fixture records** covering several forks. Some scenarios have multiple representations. The authors also count 21,437 blockchain test cases, distinct from the 104,901 RLP fixtures below. A source directory describes where a test originated. Read the actual fork from the case index.

| Format | All forks | What must match |
|---|---:|---|
| `transaction_test` | 750 | Transaction bytes, hash, sender and intrinsic gas where specified, or the accepted rejection class |
| `state_test` | 83,559 | Pre-state, environment and the indicated transaction variant → expected exception handling, state root, log hash and any supplied receipt, post-verifications and state fields |
| `blockchain_test` | 104,901 | Genesis and RLP sequence → valid prefix, expected invalid block class, head hash and post-state or root |
| `blockchain_test_engine` | 83,694 | Engine requests, status, validation and expected final state |
| `blockchain_test_engine_x` | 83,694 | Respect the grouped starting state. Report Engine X delivery and full-sync wire delivery as separate runs over the same inputs |
| `blockchain_test_engine_reorg` | 416 | Start fresh per case, follow a permitted response branch and verify the corresponding chain state |
| `blockchain_test_sync` | 18 | Sync from a peer and verify the resulting chain and state |

### How to count a pass

- Freeze a manifest for each fork, format and delivery route. Identify each record by format, fork, relative JSON path, fixture ID and fixture hash. Record the manifest digest, upstream release, implementation commit, compiler, libraries, CLI flags and architecture for each run.
- For a state record expand **each** `post[fork][i]`. Use its `indexes.data`, `indexes.gas` and `indexes.value`, the applicable access list, chain configuration and signed bytes. Keep the post ordinal in diagnostics. An indexed record passes only when all its entries pass.
- Separate three outcomes. A transaction rejected before execution does not advance state. A valid transaction that reverts still incurs fees and advances the sender nonce. A host crash is always a failed test. Compare specified exception alternatives by meaning. Catching any error is insufficient.
- Compute the denominator from the frozen selection before running anything. Missing, skipped, unsupported, crashed, timed-out and unexpected results block release. Keep other forks visible in a separate scope. Track regressions by ID even when the aggregate improves.
- Use the fixture as the pinned expectation. For unexplained divergence, rerun the same inputs with [EELS](https://github.com/ethereum/execution-specs/tree/391d8a05d5cb182542ac7e7330c858b6ee03f990/packages/testing) and [Geth evm t8n](https://github.com/ethereum/go-ethereum/blob/d3ba1c855165511672968a391c4b51dbfc8db3a0/cmd/evm/README.md). Compare the first divergent frame, PC, opcode, gas, stack and state change. Minimise the case. Never resolve a discrepancy by majority vote.
- On each change run local checks, the affected groups and all previous regressions. Nightly run the entire supported profile. At release rerun from a clean build on both target architectures. For a pin change archive the old manifest and review every removed, added or changed record before adopting the new baseline.

## 11. Engineering backlog

The checklist contains 105 stable work items. The original 79 retain their identifiers. The eight discovery items S01–S08 are specified in section 2. The other 97 follow below. Start each branch at its decision gate. A linked test illustrates the task. Use the whole declared selection for acceptance. The offline checklist lets you filter by group and export review marks.

### R · REVM comparison

Run both the engine contest and the language experiment. Preserve unfavourable results.

- [ ] **R01 · Reproduce both engines** — Freeze both commits, builds, features, backend, CPU and identical inputs. Record an A/A run and a blind wrong-output check.
- [ ] **R02 · Separate frame and full costs** — Run warmed paired frames and in-memory transitions. Add real blocks and storage-inclusive replay for a block or client claim. Keep validation and hashing costs visible.
- [ ] **R03 · Adversarial workloads** — Include cold storage, nested failures, large memory and precompile-heavy blocks. Publish all failures, tail costs, RSS and allocations.
- [ ] **R04 · Compare language controls** — Run L01–L06 with valid twins and the strongest equivalent Rust design. Publish first detection stage, escape surface and effort.
- [ ] **R05 · Repeat independently** — Repeat on a clean second architecture with raw samples, paired intervals, flags and a signed decision against the predeclared thresholds.

### D · Settlement and BloodVM

Start with a single-ledger contract. Stop before a custom VM unless G5 passes.

- [ ] **D01 · Register and rights** — Identify authority for each asset and command. Freeze units, policy version, expiry, identity disclosure, issuance and revocation rules.
- [ ] **D02 · Contract baseline** — Run one successful DvP, failed second leg, duplicate and competing reservation. Reconcile exact balances, logs, fees and nonces.
- [ ] **D03 · Restricted host alternative** — Test the same commands with a fixed allowlisted module and compare its maintenance, trust, privacy and performance to contracts. Record any residual gap.
- [ ] **D04 · Specify the native guest** — Freeze portable bytecode, canonical encoding, deterministic arithmetic, resource kinds, verifier, capability scope, version and metering. Reject unknown versions.
- [ ] **D05 · Attempt illegal transitions** — Reject duplicated assets, moved-from references, stale grants, leaked locks and out-of-fuel during cleanup. Compare interpreter and independent state model.
- [ ] **D06 · Integrate one commit path** — Stage both namespaces in one overlay. Inject interruption before and after the durable write. Rebuild exact roots, receipts and outbox with no double effects.
- [ ] **D07 · Shadow without authority** — Replay successful and rejected commands read-only against the baseline. Compare economic outcomes and separate gas and fees. Block all external writes.
- [ ] **D08 · Rehearse activation and exit** — Dry-run a versioned cutover, pause, restore and reader retention. Prove invariant preservation for open locks, balances, retries and old receipts.

### F · Ordering and finality

Assess every option. Build only the chosen route and retain evidence for any exclusion.

- [ ] **F01 · One-writer prototype** — Check parent and next sequence atomically, deduplicate commands, recover after commit before reply and isolate a stale leader. Document operator trust.
- [ ] **F02 · Ethereum and validity settlement** — Define the canonical contract, proof inputs, single-use predecessor, data publication and finality depth or finalised checkpoint. Exercise competing proofs, delay, forced inclusion and reconstruction.
- [ ] **F03 · Permissioned ordering** — For a BFT candidate exercise one unavailable signer, a quorum loss, rejoin and membership rotation. Verify ordered replay and query consistency.
- [ ] **F04 · Canton fit** — Assign Daml parties, rights, disclosures and synchronizer. Test both legs on the same ledger or record the distinct evidence and recovery for an external leg.
- [ ] **F05 · Failure and cost review** — For the selected route rehearse data withholding, authority loss, delayed confirmation, upgrade and recovery. Measure time to durable finality, bytes and cost per completed trade.

### P · Test infrastructure

Build reproducible inputs and one reporting path before adding features.

- [ ] **P01 · Toolchain lock** — Record the Blood revision, native dependencies, target and flags. Replay the same inputs on clean builds and compare byte-for-byte results.
- [ ] **P02 · Release inventory** — Verify the archive SHA-256 and reconcile each format with the official totals. Preserve the fork and transitions exactly as indexed.
- [ ] **P03 · Input adapters** — Decode hex quantities separately from byte arrays. Preserve leading zero bytes and reject malformed sizes. Expand every post variant.
- [ ] **P04 · Failure reporting** — Perturb one expected word, root or error in a copy. Confirm a failed comparison, a nonzero exit and an exact reproduction command.
- [ ] **P05 · Runner integrity** — Unknown cases, duplicate results, unsupported tests, crashes, timeouts and unexecuted rows must prevent a green selection.

### V · Bytecode interpreter

Run isolated frames with deterministic inputs and measured execution gas.

- [ ] **V01 · Frame boundary** — Return 42 from 0x602a5f5260205ff3 at 16 gas. At 15 gas the frame halts exceptionally. Start with no intrinsic transaction cost. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/ported_static/vmIOandFlowOperations/test_return.py)
- [ ] **V02 · Dispatch** — Classify every byte from 0x00 to 0xff. STOP and fall-through succeed. All non-dispatch bytes halt exceptionally on execution. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_all_opcodes.py)
- [ ] **V03 · Stack** — Check the 1,024-word limit, underflow, DUP1–16 and SWAP1–16 including exact minimum heights. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_dup.py)
- [ ] **V04 · Immediates** — PUSH0–32 charge correctly. Right-pad truncated immediates with zero bytes. Exclude PUSH data from jump destinations. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_push.py)
- [ ] **V05 · Arithmetic** — Exercise operand order, wraparound, zero divisors, minimum signed integer divided by minus one, SMOD and SIGNEXTEND. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/ported_static/vmArithmeticTest/test_sdiv.py)
- [ ] **V06 · Wide arithmetic** — Check ADDMOD and MULMOD with full intermediate precision and zero modulus. Meter EXP by exponent byte length. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/ported_static/vmArithmeticTest/test_mulmod.py)
- [ ] **V07 · Boolean and bit logic** — Verify comparisons, sign handling, BYTE order and shifts of 0, 255, 256 and larger. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/constantinople/eip145_bitwise_shift/test_shift_combinations.py)
- [ ] **V08 · CLZ** — Return 256 for zero and 0 for the top bit. Charge five gas. Check before and after activation using the appropriate fork. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7939_count_leading_zeros/test_count_leading_zeros.py)
- [ ] **V09 · Control flow** — Reject a taken jump into PUSH data. Ignore an invalid destination on untaken JUMPI. Confirm PC, GAS and JUMPDEST costs. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_dynamic_jump.py)
- [ ] **V10 · Memory** — Check 31/32/33 byte growth, zero initialisation, MSIZE rounding and quadratic expansion. Charge before allocating. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/ported_static/stMemoryTest/test_mem33b_single_byte.py)
- [ ] **V11 · Copies and hashing** — Test copy padding, overlapping MCOPY in both directions and a zero length at a huge offset. Verify Ethereum Keccak on empty and nonempty memory. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip5656_mcopy/test_mcopy.py)
- [ ] **V12 · Environment** — Check address context, calldata, code, caller, origin, price, value and block fields. Check BLOCKHASH at distances 0, 1, 256 and 257. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_blockhash.py)
- [ ] **V13 · Blob context** — Check indexed versioned hashes, missing hashes, BLOBBASEFEE and transaction-specific visibility. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip4844_blobs/test_blobhash_opcode.py)
- [ ] **V14 · Return and halt** — Preserve output on RETURN and REVERT. Treat exceptional faults separately. RETURNDATACOPY must fault beyond the buffer. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/byzantium/eip211_return_data/test_call.py)

### J · State and calls

Prove nested execution rolls back exactly the changes owned by each frame.

- [ ] **J01 · Accounts** — Separate absent, empty, touched and deleted accounts. Compare EXTCODEHASH and storage after deleting and recreating an account. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/constantinople/eip1052_extcodehash/test_extcodehash.py)
- [ ] **J02 · Journal** — Commit a child then revert the parent. Recover balances, nonces, code, storage, logs, refunds and deletion markers. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip6780_selfdestruct/test_journal_revert.py)
- [ ] **J03 · Storage** — Cover clean, dirty, restored and cleared SSTORE patterns with original/current/new values, the stipend guard and correct refund accounting. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/istanbul/eip2200_net_gas_metering/test_sstore_combinations.py)
- [ ] **J04 · Warm access** — Seed access lists, sender, destination, coinbase and precompiles as applicable. Revert child-only warming and preserve caller warming. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/berlin/eip2929_gas_cost_increases/test_warm_status_revert.py)
- [ ] **J05 · Transient state** — Test TSTORE and TLOAD ownership across CALL and DELEGATECALL, rollback and reset at the next transaction. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip1153_tstore/test_tstorage_clear_after_tx.py)
- [ ] **J06 · Logs** — Exercise LOG0–4 data, topics, emitting address, order, bloom and removal of child logs on revert. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_log.py)
- [ ] **J07 · Calls** — Test CALL, CALLCODE, DELEGATECALL and STATICCALL for caller, value, code and storage ownership. Verify output buffer copying and result flags. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_call.py)
- [ ] **J08 · Gas forwarding** — Cover the 63/64 cap, stipend, depth limit, insufficient balance, value transfer, account creation and unused child gas. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/opcodes/test_call_and_callcode_gas_calculation.py)
- [ ] **J09 · Static protection** — Reject storage writes, TSTORE, logs, value-transferring CALL, creation and SELFDESTRUCT in static execution, including nested calls. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/byzantium/eip214_staticcall/test_staticcall.py)
- [ ] **J10 · Deployment** — Check CREATE and CREATE2 addresses, creator nonce, collisions, constructor revert, code deposit gas and forbidden code prefix. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/constantinople/eip1014_create2/test_deterministic_deployment.py)
- [ ] **J11 · Initcode and runtime limits** — Test one byte below, at and above each limit. Check word rounding and the different effects on transactions and internal creation. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/shanghai/eip3860_initcode/test_initcode.py)
- [ ] **J12 · SELFDESTRUCT** — Separate balance transfer from deletion. Cover same-transaction creation, a pre-existing contract, self-beneficiary and reverted calls. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip6780_selfdestruct/test_selfdestruct.py)

### C · Precompiles

Exercise every active address through ordinary calls using established cryptographic backends.

- [ ] **C01 · Registry** — Cover all 18 addresses, activation forks, warm access, value handling and calls to an inactive address. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/precompiles/test_precompile_absence.py)
- [ ] **C02 · Basic precompiles** — Check ECRECOVER including invalid inputs, SHA-256, RIPEMD-160 padding and IDENTITY at length 0, 1, 32 and 33. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/precompiles/test_precompiles.py)
- [ ] **C03 · MODEXP bounds** — Reject oversized operands using Osaka rules before allocation. Test truncated, empty and boundary inputs. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7823_modexp_upper_bounds/test_modexp_upper_bounds.py)
- [ ] **C04 · MODEXP pricing** — Exercise the repriced thresholds with exact gas and one less. Verify output length, leading zeros and zero modulus. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7883_modexp_gas_increase/test_modexp_thresholds.py)
- [ ] **C05 · BN254 and BLAKE2F** — Check ADD, MUL and PAIRING, invalid encodings, empty pairing, BLAKE2F length, final flag and round-based charging. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/byzantium/eip197_ec_pairing/test_ecpairing.py)
- [ ] **C06 · Point evaluation** — Check commitment, versioned hash, proof, input length and specified success output via a pinned KZG library. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/cancun/eip4844_blobs/test_point_evaluation_precompile.py)
- [ ] **C07 · BLS12-381** — Exercise all seven operations, encoding, infinity, subgroup checks where required, MSM discounts and malformed lengths. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip2537_bls_12_381_precompiles/test_bls12_variable_length_input_contracts.py)
- [ ] **C08 · P256VERIFY** — Test address 0x100, invalid input returning empty data, successful output and the 6,900-gas boundary. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7951_p256verify_precompiles/test_p256verify.py)

### T · Transactions and state roots

Execute one signed transaction under Osaka and compare the exact post-state.

- [ ] **T01 · Envelope and RLP** — Decode legacy and types 1–4. Reject noncanonical lengths, trailing bytes, unsupported tags and malformed access lists. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/validation/test_transaction_rlp.py)
- [ ] **T02 · Signatures** — Check sender recovery, chain ID, parity, scalar ranges, high-s rules and transaction hash with a reviewed backend. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/spurious_dragon/eip155_simple_replay_attack_protection/test_chain_id.py)
- [ ] **T03 · Validity** — Check nonce, max nonce, sender code restrictions and funding. Invalid transactions must leave state untouched. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/validation/test_transaction.py)
- [ ] **T04 · Fee market** — Check base fee, fee caps, priority fee, upfront affordability, effective gas price, fee burn and beneficiary credit. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/london/eip1559_fee_market_change/test_tx_type.py)
- [ ] **T05 · Intrinsic gas** — Exercise calldata, access-list duplicates, creation and initcode, calldata floor, refunds and the exact block gas remaining. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip7623_increase_calldata_cost/test_refunds.py)
- [ ] **T06 · Osaka gas limit** — Check transaction gas limit immediately below, at and above 2^24 and at the activation boundary. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7825_transaction_gas_limit_cap/test_tx_gas_limit.py)
- [ ] **T07 · Blob transactions** — Check destination, versioned hashes, count caps, blob fee cap, execution effects and separation of pooled sidecars from block bytes. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7594_peerdas/test_max_blob_per_tx.py)
- [ ] **T08 · Set code** — Check authorisation tuples, skipped invalid entries, authority nonce, delegated calls, clearing, refunds and persistence across execution revert. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip7702_set_code_tx/test_set_code_txs.py)
- [ ] **T09 · Settlement** — Separate pre-execution rejection, success, REVERT and exceptional halt. Check nonce, gas charged, logs, receipt status and returned data. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip7623_increase_calldata_cost/test_execution_gas.py)
- [ ] **T10 · State commitment** — Build storage and account Merkle Patricia tries with canonical RLP, compact paths, embedded nodes and deletion. Compare full rebuild and incremental roots. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/mpt/test_storage_trie_structure.py)
- [ ] **T11 · State runner** — For every selected post entry compare its state root, logs hash, expected exception alternatives, receipt and specified state fields when present. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/mpt/test_account_trie_structure.py)
- [ ] **T12 · Differential replay** — Run identical transactions through EELS and Geth. Minimise mismatches and add regressions. Investigate all disagreements against the pinned spec.

### B · Block execution

Validate complete blocks from an explicit parent state with no networking.

- [ ] **B01 · Header and body** — Check parent linkage, time, number, gas, base fee, withdrawals, post-Merge header constraints and encoded block size at the exact limit. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7934_block_rlp_limit/test_max_block_rlp_size.py)
- [ ] **B02 · System calls** — Apply beacon roots and history storage at their specified points. Check gas treatment and system effects without extra user receipts. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip2935_historical_block_hashes_from_state/test_block_hashes.py)
- [ ] **B03 · Withdrawals and requests** — Apply withdrawals and derive deposit, withdrawal and consolidation requests in canonical order. Recompute the requests hash. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/prague/eip7685_general_purpose_el_requests/test_multi_type_requests.py)
- [ ] **B04 · Blob schedule** — Load the chain-configured BPO schedule. Test excess blob gas, Osaka reserve pricing, target and maximum across transitions. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7918_blob_reserve_price/test_blob_reserve_price_with_bpo_transitions.py)
- [ ] **B05 · Commitments** — Recompute transactions, receipts, withdrawals and state roots, cumulative gas, logs bloom, blob fields and block hash. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/mpt/test_index_trie_structure.py)
- [ ] **B06 · Block runner** — Replay genesis and ordered RLP blocks. Reject at the specified block and error class, protect the last valid state and compare the expected head. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/frontier/validation/test_header.py)
- [ ] **B07 · Canonical replay** — Pin reproducible mainnet block ranges, parent snapshots and hashes. Compare each intermediate header commitment on replay and restart.

### H · Fork coverage

Add profiles independently. Require historical parity to claim replay from genesis.

- [ ] **H01 · Fork selector** — Resolve rules once from chain config, block and timestamp plus Merge context. Fail closed on unknown forks. Exercise boundaries before, at and after. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7825_transaction_gas_limit_cap/test_tx_gas_limit_transition_fork.py)
- [ ] **H02 · Recent history** — Work back through Prague, Cancun, Shanghai and Paris. Check opcode availability, gas schedules, transaction types and system contracts. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/osaka/eip7951_p256verify_precompiles/test_p256verify_before_fork.py)
- [ ] **H03 · Earlier history** — Cover pre-Merge execution, rewards, uncles, difficulty rules, DAO state change and historical gas schedules. Distinguish supported replay and header verification.
- [ ] **H04 · Transitions** — Run every advertised transition label separately including scheduled special transitions. Exercise reorganisations both ways when a node is available. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/reorg/test_fork_boundary_reorg.py)
- [ ] **H05 · Amsterdam readiness** — Pin scheduled activation independently. Track instruction bytes, block access lists, gas, logs, size and request changes. Test every adopted EIP and transitions on both sides before enabling. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/amsterdam/eip7928_block_level_access_lists/test_block_access_lists.py)

### N · Execution client

Build the networked client around the same block executor. Pair it with a consensus client.

- [ ] **N01 · Durable chain** — Commit blocks, state and indices atomically. Test interruption, restart, unwind, pruning, receipts and side branches against reference roots. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/mpt/test_account_trie_structure.py)
- [ ] **N02 · Engine API** — Version methods by fork. Check authentication, capability negotiation, payload validation, status, latest valid hash and error codes. [Reference ↗](https://github.com/ethereum/execution-apis/tree/main/src/engine)
- [ ] **N03 · Fork choice** — Preserve canonical, safe and finalised references. Handle absent parents and competing branches using allowed Engine API outcomes. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/reorg/test_forkchoice_behaviour.py)
- [ ] **N04 · Reorganisations** — Run each reorg fixture in isolation. Follow permitted branches, verify receipts and log removal and reinsert eligible transactions. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/reorg/test_tx_receipts_logs_reorg.py)
- [ ] **N05 · Transaction pool** — Exercise nonce gaps, repricing, replacement, eviction, revalidation, blob sidecars and propagation. Keep local policy separate from validity.
- [ ] **N06 · Block production** — Build, retrieve and re-import payloads. Check fee recipient, withdrawals, ordering, transaction selection and fork constraints. [Reference ↗](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/tests/reorg/test_payload_building_reorg.py)
- [ ] **N07 · Public RPC** — Run the execution-apis compatibility tests. Add receipt, log, state-tag, call, estimate and subscription cases around reorgs. [Reference ↗](https://github.com/ethereum/execution-apis/tree/main/tests)
- [ ] **N08 · Networking** — Check discovery, peer handshake, eth messages, block and transaction propagation, supported sync protocols and peer recovery. [Reference ↗](https://github.com/ethereum/hive/blob/master/docs/overview.md)
- [ ] **N09 · Synchronisation** — Exercise supported sync modes, verify downloaded roots, resume after disconnect and check catch-up against an independent peer. [Reference ↗](https://github.com/ethereum/hive/blob/master/docs/overview.md)
- [ ] **N10 · Interoperability** — Run pinned Hive RLP, Engine, Engine X, wire, sync and reorg suites separately. Exercise live testnet operation with multiple CL implementations. [Reference ↗](https://github.com/ethereum/hive/blob/master/docs/overview.md)

### Q · Release evidence

Run these checks throughout development and require them for the relevant release scope.

- [ ] **Q01 · Fork and format gates** — Reject an empty selection and any missing, excluded, timed-out or failed in-scope case. Preserve pass identities between builds.
- [ ] **Q02 · Property tests** — Generate bounded sequences of nested calls, checkpoints and faults. Verify rollback, isolation, determinism and equivalent trie roots.
- [ ] **Q03 · Differential tests** — Reproduce on two architectures and debug and optimised builds. Store seeds, trace the first divergence and reduce to one case.
- [ ] **Q04 · Resource limits** — Measure peak memory and timing on worst-case valid workloads. Extreme offsets must produce protocol outcomes without host overflow or process failure.
- [ ] **Q05 · Performance** — Apply R01–R05 against frozen REVM, separating core, storage and hashing. Compare Beth separately with a pinned client only for matching end-to-end scope.
- [ ] **Q06 · Operational readiness** — For a live node require dependency and compiler review, independent assessment, upgrade rehearsals, monitoring, recovery drills and a shadow run.

## Further references

- [Osaka opcode dispatch](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/src/ethereum/forks/osaka/vm/instructions/__init__.py) and [precompile registry](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/src/ethereum/forks/osaka/vm/precompiled_contracts/mapping.py)
- [Fixture types and oracle fields](https://github.com/ethereum/execution-specs/tree/391d8a05d5cb182542ac7e7330c858b6ee03f990/packages/testing/src/execution_testing/fixtures) and [direct consumer setup](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/running_tests/consume/direct.md)
- [Hive simulator catalogue](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/running_tests/hive/images/reference.md) and [JSON-RPC compatibility](https://github.com/ethereum/execution-apis/blob/main/docs-api/docs/tests.md)
