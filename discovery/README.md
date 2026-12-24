# Discovery | Ten person-days

Use the linked issues for live decisions and comments. Each snapshot is a complete brief for an offline Codex worker. The queue is intentionally small. A single S08 decision packet should reconcile all seven preceding reports.

| Spike | GitHub issue | Blocked by | Cap in person-days |
|---|---|---|---:|
| [S01](S01.md) | [#1 · Define the trade, authority and acceptance targets](https://github.com/mazshakibaii/bevm/issues/1) | None | 0.5 |
| [S02](S02.md) | [#2 · Rebuild the pinned tools and falsify the parity harness](https://github.com/mazshakibaii/bevm/issues/2) | #1 | 1 |
| [S03](S03.md) | [#3 · Compare three Osaka frames in BEVM and REVM](https://github.com/mazshakibaii/bevm/issues/3) | #2 | 2 |
| [S04](S04.md) | [#4 · Test Blood safeguards against idiomatic Rust controls](https://github.com/mazshakibaii/bevm/issues/4) | #2 | 1.5 |
| [S05](S05.md) | [#5 · Calibrate paired frame costs and the REVM noise floor](https://github.com/mazshakibaii/bevm/issues/5) | #3 | 1 |
| [S06](S06.md) | [#6 · Exercise contract-only DvP before considering BloodVM](https://github.com/mazshakibaii/bevm/issues/6) | #1 | 2 |
| [S07](S07.md) | [#7 · Compare finality and recovery across six settlement routes](https://github.com/mazshakibaii/bevm/issues/7) | #1 | 1 |
| [S08](S08.md) | [#8 · Reconcile discovery evidence and recommend the next spend](https://github.com/mazshakibaii/bevm/issues/8) | #3, #4, #5, #6, #7 | 1 |

```mermaid
flowchart TD
  A["S01 · Trade and targets"] --> B["S02 · Reproducibility"]
  A --> F["S06 · Contract settlement"]
  A --> G["S07 · Finality"]
  B --> C["S03 · Frame execution"]
  B --> D["S04 · Language controls"]
  C --> E["S05 · Frame costs"]
  C --> H["S08 · Decision packet"]
  D --> H
  E --> H
  F --> H
  G --> H
```

Read [AGENTS.md](../AGENTS.md). Keep evidence in `evidence/Sxx/`. The host checks native dependencies and [queue.json](queue.json), then confirms the assignment. A closed blocker can represent a negative finding, so read its report before relying on the outcome. If essential inputs are missing, record the limitation and complete the independent checks. Never treat missing measurements as success.

At S08 present separate G0 and G1 recommendations and a provisional G5/G6 shortlist. Stop at this boundary until a new scope is agreed.
