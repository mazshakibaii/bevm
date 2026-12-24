# Triage labels

| Label in mattpocock/skills | Label in our tracker | Meaning |
|---|---|---|
| `needs-triage` | `needs-triage` | Awaiting assessment |
| `needs-info` | `needs-info` | Missing a decision or input |
| `ready-for-agent` | `ready-for-agent` | Specified for autonomous work once all blockers close |
| `ready-for-human` | `ready-for-human` | Needs human judgement or action |
| `wontfix` | `wontfix` | Work deliberately declined |

Choose one current role. A ticket with a conflicting label stays out of the agent queue. The [setup workflow](../../.github/workflows/discovery.yml) can reapply missing labels and the initial dependency graph without modifying existing labels or removing links.
