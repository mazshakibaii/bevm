# Domain docs

Read [GLOSSARY.md](../../GLOSSARY.md) and relevant [architecture decisions](../adr/) before exploring a task. Use one shared vocabulary across discovery. Keep the distinction between the Ethereum engine, client and native runtime in issue titles, module names and evidence.

If a new concept changes the meaning of a test or public contract, update its definition in the same branch. Keep provisional hypotheses in the spike report. Record accepted architectural decisions in consecutively numbered Markdown files in `docs/adr/` with context, decision, consequences and links. Surface conflicts explicitly and supersede previous decisions with a new ADR.

Use `domain-modeling` for terminology and `codebase-design` for competing designs. The [decision template](../../parity/evidence/decision.template.md) captures gate evidence and sign-off separately.
