# Triage labels

| Label | Meaning |
|---|---|
| `needs-triage` | Awaiting assessment |
| `needs-info` | Missing a decision or input |
| `ready-for-agent` | Specified for autonomous work once all blockers close |
| `ready-for-human` | Needs human judgement or action |
| `wontfix` | Work deliberately declined |

Choose one current role. A ticket with a conflicting label stays out of the agent queue. If a label is missing, the host can restore it with `gh label create NAME --repo mazshakibaii/bevm`.
