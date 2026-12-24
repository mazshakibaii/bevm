# Decision record

Copy once per decision. Preserve earlier revisions. Keep the evidence under a unique immutable run identifier.

| Field | Value to complete |
|---|---|
| Gate and date | G0–G8, date, superseded record |
| Owner and independent reviewer | Names and sign-off references |
| Product and scope | Engine, rules, network, enabled modules, readers and finality route |
| Prior hypothesis | Target sheet version and measurement plan frozen before the run |
| Baseline and alternatives | Comparator, simplest substitute and cost |
| Pins and environment | Commit, compiler, dependencies, flags, machine and manifests |
| Evidence | Raw samples, negative cases, traces, replay commands and digests |
| Actual vs required | Record each threshold and unresolved discrepancy separately |
| Decision | Open until signed. Choose go, hold, stop or reopen. |
| Authority | What is now allowed and what stays disabled |
| Next spend and review | Effort ceiling, date, owner and retest trigger |
| Recovery | Rollback boundary, pause, restore, reconciliation and escalation |

## Required attachments

- Applicable dependencies and signed prior decisions or reasons for exclusion.
- All affected workloads, machine-specific results, shrunk counterexamples and untested scope.
- Named responsibility for policy, asset authority, ordering, proof, data retention, key control and finality where relevant.
- For a deployment, the last known good checkpoint, activation version, upgrade rehearsal and incident contacts.
