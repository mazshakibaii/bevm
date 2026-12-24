# Rule for run-02, committed before it ran

run-01 stays in evidence and its verdict stays inconclusive. Its A/A intervals for `exact-42` and `revert-42` passed 1.05.

- One change: the target for the fastest batch goes from 80 ms to 240 ms. The reason is the host's drift over about a second in `host-noise.log`, not the A/B result.
- Same binaries, core, warm-up, 30 pairs and gate.
- There is no third run on this machine. If the A/A fails again, S05 reports timing as inconclusive.
- Two attempts raise the chance of one passing by luck, so the report must give both.
