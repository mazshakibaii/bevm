# S08 · A receipt before a new engine

24 December 2026 · [#8](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S08.md) · evidence through `64d87e172a14aa2d5c774778f478054c5850413d` · **recommendations for review, unsigned**

**Keep REVM and ordinary contracts in the simulator.** The next useful outcome for the proposed reconciler is to recover a missing reply by fill ID and independently verify both balances. S06 proved the atomic exchange in memory. It did not provide that recovery. No tested gap requires a new execution library, native language or network.

- [G0 · Hold scoring](G0.md) until owners agree targets and QA can reproduce the chosen build profile.
- [G1 · Stop BEVM funding after discovery](G1.md). Retain the prototype and its counterexamples. The assurance comparison showed no qualifying advantage. Both timing controls failed.
- [G5 and G6 · Proposed next work](options.md) keeps native execution out and one writer in the lab. Consider **at most 10 new person-days** for D01–D03 only after a fresh decision. **Zero additional days authorised here.**

## What the evidence covers

Each row identifies the submitted revision and integration commit. Links carry the actual commands, expected values, failures and limitations. A closed experiment can have a negative result.

| Issue and report | Slice → main | Result and artifact | Days / cap |
|---|---|---|---:|
| [#1](../S01/report.md) | `ecaf31a` → `d0f84a9` | [14/14 answers](../S01/targets.md), [seven outcomes](../S01/trade.md) for 100 TEST against 100,000 pence. Proposed, no endorsements. | 0.05 / 0.5 |
| [#2](../S02/report.md) | `b58e840` → `2316062` | [Builds](../S02/lock.json), 43/43 interpreter tests, 72/72 matching libraries at a fixed path. 357,032 indexed, 94 selected twice, **0/94 executed**. [Six fault injections](../S02/negative.log), two clean controls. | 0.09 / 1 |
| [#3](../S03/report.md) | `290c765` → `585fe53` | [8/8 paired traces](../S03/traces.jsonl), including Prague invalidity. REVM 235/235 smoke, BEVM 156/235 plus 79 unsupported. Three injected faults caught. | 0.06 / 2 |
| [#4](../S04/report.md) | `82b67ca` → `5aa680d` | [50 programs](../S04/controls.csv) plus [four nested programs](../S04/nested/controls.csv). 27/27 valid twins passed. Nine predeclared cases, three exploratory. Both languages allowed a wrong-parent rollback. | 0.06 / 1.5 |
| [#5](../S05/report.md) | `3fe1e1f` → `64d87e1` | [First](../S05/run-01.json) and [repeat](../S05/run-02.json) each had 90 A/A and 90 A/B pairs. 720/720 timed results correct, **0/2 usable screens**. Wrong adapter aborted both times. | 0.08 / 1 |
| [#6](../S06/report.md) | `739f601` → `8a5a72d` | [29 scenarios](../S06/failure-matrix.md), 159 requests including seven setup. 131 success, 26 revert, one halt, one refused nonce. 159/159 agreed on shared py-evm fields. 13/13 mutants caught. | 0.06 / 2 |
| [#7](../S07/report.md) | `4b1b367` → `bbea60e` | [Six routes](../S07/trust-matrix.md). Eight bounded configurations excluded double settlement, eight weakened cases yielded counterexamples. 23/23 tests passed. No live drill. | 0.08 / 1 |
| #8 · this packet | base `64d87e1` | Seven reports reconciled, two draft records and one shortlist. Signatures pending. | 0.05 / 1 |

**Estimated total 0.53 of 10 person-days.** Eight hours per day. S01 and S02 include setup, failures, repeats and reviews. For S03–S07 the worker estimates are 0.03, 0.04, 0.04, 0.03 and 0.03. Add host and parallel review estimates of 0.03, 0.02, 0.04, 0.03 and 0.05 respectively. S08 includes review and integration allowance. These are rounded effort estimates, including simultaneous sessions additively. They do not measure staffing cost or predict human delivery time. Unused capacity expires with discovery.

## Assumptions still open

- **S01.** The sponsor, manual reconciliation problem, register authority, sequencing, participant grants, role visibility, fault tolerance, volumes and budgets are proposals. No authority has accepted the lab finality rule.
- **S02.** Trust in the chosen releases, distribution, lock and reported statuses remains external. The checker assumes upstream `fixture_hash` binds every expectation. All 94 hashes match. This selection omits the 14,664 Osaka state tests. REVM with std was sufficient only for the chosen adapter.
- **S03–S05.** Hand calculations, empty frames and the compared trace fields do not establish full semantics. The controls assume required lints, a Rust bare build and trusted dependencies. Untested [L01–L06 cases](../S04/report.md#untested), single-author design choices, CPU isolation, optimiser effects, check costs, unequal analysis work and machine coverage limit inference. See [G1](G1.md).
- **S06.** The writer and issuers must be honest. The wrapper trusts asset errors and premature submission can burn the ID. Test tokens lack callbacks, transfer fees and upgrades. IDs stand in for participant nonces, parent hashes for roots and timestamps for trusted ticks. Ignoring a reply did not simulate storage loss. No holds, audit or general invalid-input coverage. The Prague comparison omits balance views and call frames.
- **S07.** Honest confirmers, validator weights, proof and data flags, operator availability, durable recovery and service of stored copies are assumptions. Cash-only conflict protection is inferred from the units case. Model safety gives no liveness guarantee. Fixed costs, volume, gas, discounts and resource use in the [desk model](../../experiments/finality/costs.py) are hypothetical. Neither privacy nor pricing is verified.

## Replay from the repository root

Use a fresh checkout with the prerequisites in each report. These commands exercise the relevant evidence. Use the linked native recipes for full regeneration, including S02's archive and S06's independent Prague comparison. Never rescore a subset after an error.

```bash
# S01 · count answered target rows and repeat the detailed check in S01
test "$(grep -cE '^\| [^|]+[?] \| .+ \|\s*' evidence/S01/targets.md)" = 14
# S02 · synthetic negative checks, independent of any upstream fixture score
bash tools/repro/negative.sh /tmp/s08-negative
# S03 · fail on any change to the named gaps
bash adapters/replay.sh /tmp/s08-frames
bash adapters/mutants.sh /tmp/s08-frames/revm-frame /tmp/s08-mutants
# S04 · requires the Rust bare target, clippy and the pinned compiler
bin=$(bash tools/blood/install.sh)
PATH="$bin:$PATH" python3 -B experiments/controls/controls.py run /tmp/s08-controls
# S05 · to reproduce all 117 tests, restore the private runs/S05 archive first
(cd runs/S05 && sha256sum --quiet -c ../../evidence/S05/archive.sha256)
bash experiments/bench/build.sh /tmp/s08-bench
export S05_PAIRS="$PWD/runs/S05/pairs"
export BEVM_FRAME=/tmp/s08-frames/bevm-frame REVM_FRAME=/tmp/s08-frames/revm-frame
export BEVM_BENCH=/tmp/s08-bench/bevm-bench REVM_BENCH=/tmp/s08-bench/revm-bench
python3 -B -m unittest tests.test_bench
# S06 · full native replay with the compiled contract
export DVP_WORK=/tmp/s08-dvp
bash experiments/dvp/build.sh
export DVP_RUNNER=$DVP_WORK/target/release/dvp-runner
python3 -B -m unittest tests.test_dvp
# S07 and S08
python3 -B experiments/finality/run.py
bash tools/ci/verify.sh
bash tools/blood/check.sh
git diff --exit-code 3da34f8 HEAD -- parity/
```

The packet presence check first failed on the missing report. At the integrated prerequisite revision the host ran the suite in Ubuntu 24.04 x86-64 with all native executables and [archived pairs](../S05/archive.sha256). **117/117 repository tests, 10/10 kit tests and 10,000 toy traces passed.** Default CI can skip native and private checks. Those traces cover only the toy ledger. No deployment, investment approval or accepted ADR follows from CI.

## Codex handoff

Stop after #8. Present the four recommendations to the owners. If a separate mandate arrives, read [AGENTS.md](../../AGENTS.md), the [handover](../../parity/BEVM-Handover.md), [ADR 0001](../../docs/adr/0001-discovery.md) and live dependencies. Start with one authorised issue and one branch. Require the named sponsor and authority record before proceeding beyond simulation. Preserve the kit, the frozen denominators and the distinction between pending, terminal and independently verified receipts. No downstream issues have been opened.
