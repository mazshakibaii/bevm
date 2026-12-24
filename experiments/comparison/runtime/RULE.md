# Rule for the #45 frame timings, committed before any A/A or A/B pair

- **Primary:** `sum-squares`, median of paired BEVM/REVM elapsed-time ratios with the kit's 95% bootstrap interval. `exact-42`, `short-42` and `revert-42` are secondary. All four are published.
- **Setup:** one pinned vCPU (7), otherwise quiet machine: under 15% busy on that vCPU and under 25% on the rest for 3 s, within 15 s, or no run. Unchanged S05 adapters and matched flags. A new process per batch, timed inside the adapter.
- **Work:** every batch must match literal status, gas and output. Any mismatch aborts. The BEVM with PUSH0 at 3 gas must be refused first.
- **Size:** 50 alternating pairs per case. A pilot sets one count per case for about 80 ms on the faster engine. Any batch under 50 ms makes the run inconclusive. No pair is dropped.
- **Gate:** REVM against itself runs first. All four intervals must lie inside 0.95–1.05. Otherwise the run stops, BEVM is not timed and no ratio exists.
- **Retry:** if run-01 fails the gate or the floor, one identical run-02 is allowed on the same binaries. There is no run-03. If run-01 passes, there is no run-02, and repeatability is the median of each half of its pairs. Both attempts are reported.
- **Difference from S05:** more pairs and shorter batches, each with its own count, because 240 ms batches did not settle S05.
- **Meaning:** a clean result is a cost screen for two complete adapter paths on one VM. It is not a macro, language or adoption result.

## Amendment, before any pair was timed

The first start was refused: the sandbox's own services kept every vCPU about 10% busy for 90 s, so the original 5% limit could not be met. Only that limit (now 15%) and the wait (now 15 s) changed. No pilot or pair existed. The A/A gate is unchanged and still decides.
