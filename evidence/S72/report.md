# Standalone Osaka program (#72)

24 December 2026 · base `7e4c839`

**Question.** Can one Blood executable take signed Osaka transactions as bytes, recover the signers, run all 18 precompiles in the process and match the frozen EELS fixtures without Python, Rust or another program at run time?

**Answer.** Not measured yet. The integrated commit fills in this report.

## Before

The base has no standalone program and no `standalone/` directory. Running signed bytes needs `blood.py`, `bridge.py`, the Rust `native-precompile`, `eth-tx` and `bevm-tx`. The decoder holds chain 1 as a constant. The new CI tests failed on the base because the checker did not exist.
