# Plan for the #47 timings, committed before any formal pair

- **Question:** how much less time does the current engine take than the engine at `6c9ff69`, both in Blood 0.0.21 with the same flags? There is no other engine here and no gate.
- **Cases:** the four of #45 (`exact-42`, `short-42`, `revert-42`, `sum-squares`) and five new ones. `wide` and `division` use all 256 bits, `memory` stores, loads and copies, `branches` is a selector table with internal calls, and `straight` is 5,000 instructions without a jump. `token-calls` makes 20 contract calls with storage, logs and hashing through `execute_calls`.
- **Expected results:** literals from the kit and #45, and `workloads.py`, whose interpreter shares no code with the engine. For `token-calls` the output follows from the contract, and the gas left is what `6c9ff69` reports. Every batch must match status, gas and output, or the run stops.
- **Pairs:** 30 per case, alternating order, a new process per batch, timed inside the adapter, pinned to one vCPU. A pilot sets one count per case for about 65 ms on the faster engine. No pair is dropped. A batch under 50 ms marks its case `recalibrate`.
- **Noise control:** the new engine against itself, same counts, before the comparison. A case is `noisy` if its 95% interval leaves 0.95–1.05. Its ratio is still printed, marked, and carries no claim.
- **Claim:** a case is faster only if its control is clean and its whole interval is below 1, slower only if above 1. Otherwise there is no finding. Primary: `sum-squares`.
- **Attempts:** at most two, on the same binaries. Both are reported. The second exists only for noisy or short cases, and does not replace the first.
- **Statistics:** the frozen kit's paired median ratio and bootstrap interval.

## Amendment after run-01, before any other pair

run-01 timed the engine at `4ef5f62`. Its controls were noisy for three cases and five had a batch under 50 ms, so it supports no finding for the primary case. It also showed the three tiny frames about 10% slower. That was real: the first push of a frame went through a byte loop. The engine now reads a first PUSH1 directly. So there are new binaries, and the limit of two attempts starts again with them.

Only two numbers change, both against noise: 40 pairs instead of 30, and 85 ms instead of 65 ms for the faster engine. A run now takes about three minutes.

## Second attempt on the same binaries

run-02 had noisy controls for `sum-squares`, `wide` and `memory`. run-03 is the one repeat the plan allows. It times only those three. There is no run-04.
