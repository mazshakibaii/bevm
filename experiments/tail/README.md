# Peak memory and the slowest blocks

The [whole-block timings](../blocks/README.md) give a median of batches. This measures what they hide: how much memory a program needs for one block, and how long its slowest blocks take. [RULE.md](RULE.md) says how, and the [report](../../evidence/tail/report.md) has the results so far.

| File | What it does |
|---|---|
| [samples.patch](samples.patch), [build.sh](build.sh) | The two programs of `../blocks`, changed to print the time of each block and to run a block once for its memory. If those sources change, the patch may have to follow, and the build stops until it does |
| [geth/reads.go](geth/reads.go) | The Amsterdam block `reads`, built and imported by Geth v1.17.12 with the helpers of `../blocks/geth`. [SHA256SUMS](geth/SHA256SUMS) pins it |
| [old.sh](old.sh) | The two programs behind the old figures of 1,171 MB and 671 MB, from their commits |
| [starter.c](starter.c) | Starts a program and reports its peak, without adding its own |
| [run.py](run.py), [test_run.py](test_run.py) | The driver and its tests |

## Run

You need what [`../blocks`](../blocks/README.md#run) needs, the history of the repository, and about 6 GB of disk.

```bash
W=$(mktemp -d) d=experiments/tail
bash $d/geth/run.sh "$W/geth" && bash $d/build.sh "$W/build" && bash $d/old.sh "$W/old"
python3 -B $d/test_run.py
python3 -B $d/run.py --check-only "$W/build" "$W/old" "$W/geth/cases"
taskset -c 3 python3 -B $d/run.py "$W/build" "$W/old" "$W/geth/cases" "$W/results"
```

Both programs have a test that their fixed work is the same. `cargo test --features stats` runs REVM's in `$W/build/tree/experiments/blocks/revm`, and `blood test core/bevm_blocks/blocks.blood` runs BEVM's in `$W/build/bevm/work`.

The last command of the block measures memory, waits for a quiet machine and then times. `--memory-only` stops after the memory, which other work doesn't disturb.
