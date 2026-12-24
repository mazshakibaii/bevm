# Follow-up against REVM for #47

On 24 December 2026 the owner authorized this separate check after the [Blood-only work](report.md). The host froze the candidate at `778a955a4fce589cdadc7708c92e9c235d248241` and used two private Boat VMs. The implementation is the one measured in [run 02](run-02.json), including the initial PUSH1 change. No tuning followed the REVM result.

## Frame timing

**On the 1,000-turn arithmetic frame, BEVM took 26.3% less time than REVM** (95% bootstrap interval for the reduction, 22.2–29.8%). All four cases passed the controls in the second attempt. This is a timing comparison on one AMD EPYC VM, and no gate decision follows from it.

The host reused the [rule](../../experiments/comparison/runtime/RULE.md) and [runner](../../experiments/comparison/runtime/run.py) from #45 for this new candidate. Both engines ran on CPU 7 of the same Boat VM. Each case used 50 alternating pairs with a 50 ms minimum per batch. A process per batch times execution inside the adapter. Every batch must give the expected status, gas and output. Both attempts rejected the known-bad #45 Blood binary. The previous REVM binary is byte-identical to [the one from #45](../comparison/dedicated-runtime/run-02.json).

[Attempt 1](revm-01.json) stopped at the REVM-against-itself test. The upper endpoint for `exact-42` was 1.0530, over the 1.0500 limit. [Attempt 2](revm-02.json) passed all four noise checks, then every paired comparison met the minimum duration. No pairs were dropped.

| Case | Blood median | REVM median | Paired Blood/REVM time, 95% interval | Paired ratio by half |
|---|---:|---:|---:|---:|
| `sum-squares` (primary) | 31.91 µs | 42.66 µs | 0.737 [0.702, 0.778] | 0.730, 0.748 |
| `exact-42` | 89.5 ns | 169.5 ns | 0.541 [0.500, 0.564] | 0.551, 0.517 |
| `short-42` | 54.0 ns | 153.2 ns | 0.356 [0.345, 0.375] | 0.354, 0.361 |
| `revert-42` | 89.3 ns | 165.8 ns | 0.554 [0.537, 0.569] | 0.538, 0.572 |

Ratios are medians of the 50 individual paired time ratios, so they can differ from dividing the two medians. The 1,000-turn case had a REVM self-comparison interval of 0.969–1.019 in the second attempt. Different controls apply to the [earlier comparison with the old Blood engine](report.md), which remains inconclusive on that frame.

Frame setup, including REVM code analysis, falls inside the adapter timing. Its share of the tiny-frame results was not isolated. The cases run individual synthetic frames without a host. They do not measure blocks, storage, signature verification or mixed application throughput. The [5.13× transaction result](host.md) compares two Blood versions. It has a different boundary from this comparison.

## Replay with precompiles

**14,664 of 14,664 frozen Osaka cases passed**, with 13,849 accepted and 815 invalid. The 3,504 cases unsupported in the Blood-only run all passed with the backend. The bridge handled 4,266 requests. The output `full.jsonl` was byte-identical to the release at `6c9ff69`, SHA-256 `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64`.

The [replay](../sprint/replay.sh) also passed the 94 decoder rows and 20 sample cases, caught both planted errors and matched REVM on 235 frames. All 34 Python frame tests passed, including step comparisons on 4,000 generated frames. The replay scores BEVM against the pinned fixtures. The three historical REVM adapter limitations in `check.json` come from the frozen baseline. The host did not rerun REVM over the entire state corpus.

The prototype still uses a Rust precompile backend and Python support. The result covers the frozen inputs. Gate decisions remain open.

## Reproduction and evidence

Use [the prepared environment](../../docs/evm-replay.md). On a separate quiet VM put the three verified binaries in an empty directory named by `B`. Use the optimized `new-bench` from [the performance build](../../experiments/performance/build.sh) as `bevm-bench`, and the two original #45 controls as `revm-bench` and `bevm-wrong`. Do not regenerate the wrong control by editing just the step handler on the new engine. See [the build controls](build.md).

```bash
taskset -c 7 python3 -B experiments/comparison/runtime/run.py "$B" run-01
# Only after run-01 was inconclusive
taskset -c 7 python3 -B experiments/comparison/runtime/run.py "$B" run-02

# On the replay VM, from the checkout root
. "$S/env"
BASE="$OLD/full.jsonl" bash evidence/sprint/replay.sh "$OUT"
cmp "$OLD/full.jsonl" "$OUT/full.jsonl"
BEVM_FRAME="$OUT/bin/bevm-frame" python3 -B -m unittest -v tests.test_frames tests.test_vm_arithmetic tests.test_vm_memory tests.test_vm_flow tests.test_vm_random
```

Blood 0.0.21, Clang 18.1.3, rustc 1.97.1, Python 3.12.3, x86-64 Linux. The [Blood build](../../experiments/performance/build.sh) used `--release`, libLLVM 20.1, the default x86-64-v3 target with overflow checks, and Clang 18 as linker driver with GNU ld 2.42 installed. The [pinned REVM build](../../experiments/comparison/runtime/build.sh) used `-C target-cpu=x86-64-v3 -C overflow-checks=on`, path remapping and the [release profile](../../adapters/bench/revm/Cargo.toml) with opt-level 3, 16 codegen units, thin LTO, panic abort and stripping. Its ELF comment identifies LLD 22.1.6. Both use glibc. No arm64 result is available.

The full replay ran in 143 s. The timing attempts recorded 81.0 s and 148.5 s. Token and billing totals were unavailable. Private archives under `runs/blood-performance/` contain the commands, logs, batch timings and replay outputs. SHA-256 identities follow.

```text
4e69310fbff19fa95549f06d429aa7a47bdddb00fdf45c9ad843976571ad6a00  bevm-bench
db808b34ef71ea203a868200994b5676c1f6b3863ad892bbe4f0175eb14491f7  revm-bench
4739d797ba277959453867ede4632a547ebc64de422ed8c80e1985a7cdbbcbd5  bevm-wrong
e97774e3c0d1bace2b394aa94c340c857b159c4347c29e6bf575b54832984222  build-post47.tgz
36a2c84d1c5928e7080fcedef5883ae39d8e7a02d6590c0d016b58ce63da5a50  quiet-post47.tgz
```
