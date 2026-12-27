# Whole blocks with signers recovered on several CPUs

What does [recovering signers ahead](../../core/bevm_block/run.blood) gain on 1, 2 and 4 CPUs, next to REVM with an equally parallel recovery? [RULE.md](RULE.md) says how it is timed. The [report](../../evidence/parallel-signers/report.md) has the times.

- **The programs** are those of [experiments/blocks](../blocks/README.md) with [programs.patch](programs.patch). With more than one CPU, BEVM reads with `ahead_work` on Blood's thread pool. The REVM program recovers with `rayon`, after the same header checks, and also keeps each failure until the turn of its transaction. With one CPU both recover each signer at its turn.
- **`before`** is the BEVM program of an earlier commit, to see that one CPU is no slower than it was.
- **[cases.py](cases.py)** makes faulty blocks from the bytes of `mixed`: 42 with one or two wrong transactions, early and late, for which both programs must name the first. `early` and `header` are for the time that a refusal takes.

The [differences between the programs](../blocks/README.md#where-they-differ) hold here too, and there is one more. BEVM reads the bytes of the block twice when it reads ahead, and copies each transaction twice. The REVM program does neither.

## Run

You need what [experiments/blocks](../blocks/README.md#run) needs, and `patch`. The programs are built from the last commit, and those of the report from `f64559c`. `BEFORE` is the commit to compare one CPU with, `fc12bfe` for #138. A commit without `9a1bea4` doesn't do: its program frees the result of a block before the clock is read.

```bash
W=$(mktemp -d) d=experiments/parallel-signers
bash experiments/blocks/geth/run.sh "$W/geth"
bash $d/build.sh "$W/bin" BEFORE
python3 -B $d/test_run.py
python3 -B $d/run.py --check-only "$W/bin" "$W/geth/cases"
for cpus in 3 2,3 0-3; do taskset -c $cpus python3 -B $d/run.py "$W/bin" "$W/geth/cases" "$W/results-$cpus"; done
```

`--check-only` compares the work and shows no time.
