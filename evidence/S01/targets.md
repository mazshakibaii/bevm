# S01 | Acceptance targets

Frozen for synthetic comparisons on 24 December 2026 before measurement. Every answer is proposed. Product requests dated acceptance or amendments from each listed owner and an independent reviewer. Signatures and sponsor evidence pending.

| Question | Answer, evidence and owner |
|---|---|
| Which user and workflow are blocked today? | Product · proposed persona Jo, venue reconciler, manually joins order and balance exports after lost replies. Validate with a sponsor. |
| What would be sufficient without new infrastructure? | Product · one replayable contract receipt and balances by fill ID using a local REVM harness. |
| Who controls each asset register, issuance and correction? | Settlement · registrar and cash issuer per [trade](trade.md), one fenced lab writer for both. |
| What is the role-by-field disclosure policy? | Privacy · parties and venue see their IDs, terms, order, status and own balances. Each issuer sees its leg and grants. Restricted auditor and operator see both books and replay data. Identity officer alone holds real-world mappings. Outsiders receive no trade fields. |
| What can fail or collude without violating safety? | Operations · tolerate duplicate clients, delayed replies and one writer process crash with intact storage. Trust writer, storage, policy and issuers. Zero Byzantine operators or colluding authorities tolerated. |
| Which components must remain available for progress? | Operations · venue runs matching and routing, issuers run policy feeds, Lab Operations runs writer, books, log and outbox, independent Reconciliation runs the operator verifier. Stall on missing inputs. |
| What makes the trade final and who verifies that event? | Settlement · operator verifies the durable canonical entry and replay per trade step 4. |
| What are the target throughput, burst size and duration? | Product · sweep 50–100 instructions/s steady for 1 h and 250–500/s for 30–60 s. Require 100/s and 500/s for 60 s respectively with zero dropped inputs. 85% new valid, 5% expired, 5% identical retries, 5% competing. Gross FIFO by match sequence. |
| What are the p99 limits for acknowledgement and finality? | Operations · in both phases measure ingress to durable acknowledgement (50–100 ms) and ingress to verified lab final for successes (1–2 s), including queues. Upper endpoints are lab ceilings. Count timeouts as misses. |
| What is the per-trade budget including unsuccessful batches? | Finance · £0.01–0.05, ceiling £0.05. Divide all operating, failed attempt, storage, data, proof, recovery and fee costs by unique final trades. Zero finals fails. Engineering owns maintenance at 1–2 person-days per release month, ceiling 2. Include loaded labour in the operating cap. |
| What are the recovery time, recovery point and retention limits? | Operations · restore verified service in 5–15 min (15 max), zero acknowledged loss, retain replay data 30–60 days in lab (30 minimum). |
| Which machine profiles, cohorts, weights and guards apply? | Performance · separate clean Linux x86-64-v3 and arm64 runs using the plan below. |
| Are the section 8 adoption limits accepted or amended in advance? | Performance and Assurance · propose [§8](../../parity/BEVM-Handover.md#8-revm-benchmark-and-adoption-rule) as written. Acceptance pending. |
| What is the maximum next spend, stop condition and review date? | Technical lead · discovery ceiling 10 person-days including setup and failures. Review at S08 or 8 January 2027, whichever comes first. Pause on cap or missing authority beyond simulation. |

## Frozen measurement plan

Use pinned Osaka inputs. M0 tiny exact/short/revert per case for S05 only. M1 core diagnostics, M3 block strata per §8 and M4 service mix above each reported separately. Primary G3 M2 elapsed time per matched transaction with equal weights for ETH, token, swap and DvP, splitting DvP evenly between commit and abort. Separate invalid and worst-case traffic. At least 10,000 individual events per tail and workload. Report p50/p95/p99, gas/s and peak RSS.

Require independent expected outputs before timing, checks during each batch, one isolated core, equal warmup, ≥50 ms common batches, 30 alternating pairs per case, REVM self-control first. Use the kit's paired median elapsed ratio and 95% bootstrap interval. A/A interval must lie within 0.95–1.05. Separate cold, traced and production configurations. Missing profiles, outages, short batches, unstable controls, empty groups or intervals straddling a limit are inconclusive. Keep every attempt.

Require profile parity, service budgets, bounded resources, zero critical issues and p99 and peak RSS each ≤1.20× REVM per mandatory M2 and relevant M3 cohort on both machines. Any divergence, unsupported required case, failed invariant or unexplained compiler failure blocks adoption. Performance requires BEVM/REVM upper bound ≤0.90, assurance preserved and maintenance and operations within agreed budgets. Assurance requires the same upper 95% bound ≤1.15, earlier protection on every mutant in at least two of L01–L05, no other loss, zero valid rejections and median L06 effort ≤ Rust. Otherwise retain REVM. Apply [G0 and G1](../../parity/BEVM-Handover.md#decision-register) in full, including a repeatable advantage against idiomatic Rust and a recorded or explicitly inconclusive cost screen. QA owns G0 and the VM lead owns G1.
