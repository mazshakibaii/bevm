# Transactions, BEVM against a REVM built for speed

The [published transaction timings](../workloads/RULE.md) compare BEVM with a REVM that wasn't built for speed. How much of the difference is left when it is? [RULE.md](RULE.md) says how that is timed, and the [report](../../evidence/benchmarks-fast-revm/report.md) has the result.

## The three programs

| | `bevm` | `old` | `fast` |
|---|---|---|---|
| Source | [workloads/blood](../workloads/blood/) | [workloads/revm](../workloads/revm/) | The source of `old` with [main.patch](revm/main.patch), which only adds lines |
| Processor | x86-64-v3 | Generic x86-64 | x86-64-v3 |
| Optimiser | Blood `--release` | Thin LTO, 16 codegen units | Fat LTO, 1 codegen unit |
| Allocator | System | System | jemalloc |
| Keccak | Blood's `std` | Rust | Assembly |
| Table of recent hashes | Up to 1,024 rows, in the state | None | 131,072 rows, for the whole process |
| Hash of a storage key in Rust's maps | — | SipHash | foldhash |

The settings of `fast` are those of [the whole-block program](../blocks/revm/Cargo.toml). [Reth's documentation](https://reth.rs/installation/source) describes its releases with three of them: full LTO, jemalloc and assembly Keccak. It doesn't state codegen units, a processor, the table of hashes, the maps or whether releases use profile-guided optimisation. `fast` doesn't use that, and the other settings are our choice.

Both REVM programs are version 43.0.3 and do the same work in the timer. REVM analyses bytecode outside the timer and BEVM looks for jump destinations inside it, which favours REVM.

[forget.rs](revm/forget.rs) keeps a pass of `fast` from finding the hashes of the pass before. Its test counts what the table answers in one pass. The [report](../../evidence/benchmarks-fast-revm/report.md#reproduce) says how BEVM's hits were counted:

| Workload | Hashes | Found by `bevm` | Found by `fast`, as timed | Found by `fast` if its table were kept |
|---|--:|--:|--:|--:|
| `transfer` | 3 | 1 | 1 | 3 |
| `swap` | 12 | 6 | 8 | 12 |
| `block` | 1,152 | 981 | 1,055 | 1,152 |
| `crowd` | 1,152 | 702 | 703 | 1,152 |
| `spread` | 1,152 | 639 | 640 | 1,150 |

`crowd` and `spread` lower BEVM's hit rate from 85% to 61% and 55%. They don't show what happens when hits are rare.

## Workloads

`eth`, `transfer`, `swap` and `block` are [those of the published figures](../workloads/fixtures/README.md), byte for byte. [generate.py](generate.py) adds two with the 256 steps of `block`:

| Workload | Senders and receivers | Contracts |
|---|---|---|
| `block` | 32 users who come back | 1 pool, 2 tokens |
| `crowd` | 448 users who come once | 1 pool, 2 tokens |
| `spread` | 448 users who come once | 64 pools, 128 tokens |

## Equal work

[geth.json](geth.json) pins what Geth v1.17.12 finds. Before it is written, [geth.py](geth.py) also checks Geth against a plain model of the contracts and against gas that comes from py-evm, neither of which needs one of our programs. `run.py` refuses a program that differs from the pins in one receipt, account or slot.

## Run

You need the [native prerequisites](../../docs/evm-replay.md#prerequisites), Rust 1.97.1, Go for `geth.sh` and about 1 GB of disk at a time.

```bash
W=$(mktemp -d) d=experiments/fast-revm
bash $d/geth.sh "$W/geth" && rm -rf "$W/geth/cache"
bash experiments/workloads/blood/build.sh "$W/bevm"
bash experiments/workloads/revm/build.sh "$W/old" && rm -rf "$W/old/target"
bash $d/revm/build.sh "$W/fast" && rm -rf "$W/fast/target"
python3 -B $d/test_run.py
python3 -B $d/run.py --check-only "$W/bevm/bevm-bench" "$W/old/revm-bench" "$W/fast/revm-fast" "$W/geth/cases"
taskset -c 3 python3 -B $d/run.py "$W/bevm/bevm-bench" "$W/old/revm-bench" "$W/fast/revm-fast" "$W/geth/cases" "$W/results"
```

The last command runs 2,592 batches and took 21 minutes, and can take twice that if every control has to be repeated. Each reply line of `crowd` and `spread` holds the whole state, so one batch of `spread` prints 236 MB, and more than half of the time should go into that.

`--check-only` compares the work and shows no time. To test the table and the command line of `fast`, run this in `$W/fast/crate`:

```bash
SEQUENCE="$W/geth/cases/block.jsonl" cargo test --locked --features stats -- --nocapture
```
