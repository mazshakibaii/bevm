# Run the first comparison

Use the adoption rules in sections 7 and 8 of BEVM-Handover.md. This guide describes the runnable M0 screen. M1–M4 require the corresponding engines, workload manifests and higher-level timing instrumentation. A successful screen cannot approve G3.

## Adapter boundary

Build one standalone executable per engine. Read **one** UTF-8 JSON request followed by a newline, then EOF. Write one JSON object to standard output and exit. Send logs to standard error. The main smoke adapter instead reads **many** requests. Implement the two modes separately or dispatch on the presence of `iterations`.

```json
{"id":"short-42","fork":"Osaka","code":"0x602a5f5260205ff3","gas":15,"iterations":100000,"warmup":10000}
```

Use an empty, non-static frame with gas as supplied. Apply the same conditions as the README smoke protocol. Bypass transaction fees, intrinsic gas, state persistence and precompile dispatch. Pass the code into the interpreter. Pin the same code analysis and cache policy on both sides. An exceptional frame consumes the available gas. This is the wire shape for a response. The numeric time here is illustrative.

```json
{"id":"short-42","status":"exception","gasLeft":0,"output":"0x","consistent":true,"iterations":100000,"elapsedNs":68000000}
```

1. Outside the timer decode input and construct the fixed empty environment. Execute `warmup` iterations, then obtain the first untimed observation. Do not access precomputed expectations. Consume outputs through an optimisation barrier or validated running sink.
2. Use a monotonic high-resolution clock around exactly `iterations` fresh frames. Include the same frame setup, execution and output consumption on both sides. No state carries between iterations. Compare every observed status, remaining gas and byte string to the first observation. Keep this checking cost equivalent and report its own control cost. Do not include process startup, JSON, compilation, I/O or warmup in `elapsedNs`.
3. Report actual observed fields and total elapsed nanoseconds, integer counts, lowercase hex and `consistent`. Exit non-zero on unsupported input, unexpected exceptions, host failure or inability to time. Never silently change the fork or substitute a response to keep the run alive.
4. Review the adapter sources and spot-check traces. The Python runner can verify returned fields and counts. It cannot independently establish internal timing, prevent a dishonest adapter, detect all optimiser elimination or certify an architecture.

## Run order

Run `python3 -B -m unittest discover -s tests -v`. Copy `evidence/run.template.json` to `run.json` and fill every placeholder. Include exact pins and log paths. For S03 validate the three tiny cases even while the rest of the smoke set remains unsupported. For broader work require a clean smoke run on each engine.

The tiny profile contains exact gas, gas one short and REVERT. The wide profile adds ADD wrap, CLZ, memory rounding, invalid JUMP and maximum stack. Match the same cases on every run. Use a short pilot to calibrate iterations. Give the faster engine at least 50 ms per timed batch on the fastest case. Keep the count and warmup constant for the two engines. Change the illustrative count below to the calibrated count. The output path must be new.

```sh
python3 tools/bench.py --aa --revm ./build/revm-bench --meta run.json --iterations 1000000 --out runs/aa-01
python3 tools/bench.py --bevm ./build/bevm-bench --revm ./build/revm-bench --meta run.json --iterations 1000000 --out runs/ab-01
```

Run these again using `--profile wide` on both commands and fresh output directories after implementing the wider cases. For a deliberately inconclusive pilot use `--pairs 2`. Each engine starts a new process for each case and pair. It warms up inside the process. The runner enforces a 120-second subprocess timeout. Use controlled hosts and avoid concurrent tasks.

- `run.json` records submitted metadata, binary hashes, runner and vector hashes. Preserve build logs and dependency locks separately.
- `raw.jsonl` holds one pair per case per round, with alternating engine order. A failed run can end with an incomplete pair. Retain stderr in CI.
- `summary.json` is produced only after validation of all required pairs. It contains median nanoseconds per frame, median paired ratios and percentile intervals from 5,000 resamples of pairs using a fixed seed. In A/B the numerator is BEVM. In A/A both sides are REVM. A ratio of 0.90 means 10% less time for the same work.
- A nonzero exit means a failed, incomplete, under-calibrated or noisy run. Check the report and error log. Even if A/B succeeds, discard engineering conclusions if the separate A/A control failed. A zero exit establishes a complete screen. It makes no decision about adoption.

## Evidence beyond frame costs

Use `evidence/controls.csv`, one row per implementation and case. Test at least four negative cases per L01–L05 plus their good twins. For L06 preserve counterbalanced change tickets, development and review time, and maintainer experience. Include idiomatic REVM integration and a matched Rust implementation of the same small invariant. Never compare an entire production library's source count to a small prototype.

For M1–M4 use `evidence/workloads.csv` to pin cohorts before execution. Freeze expected results and denominators separately from inputs. Emit individual event samples with monotonic start, completion, queue time, host-read time, gas, allocations and result ID. Keep measurements for frames, transactions, roots, durable writes and finality separate. Compare matching scopes only. Preserve the full fail list, the distribution and machine-level metadata.

Predeclare handling of unstable A/A measurements, empty groups, confidence intervals overlapping the threshold, outages, optional tracing and missing profiles. Treat each as inconclusive until independently resolved. Never pool x86-64 and arm64 to turn a failed machine into an apparent pass. Record the exact decision in `evidence/decision.template.md`.
