# Typed transactions with native precompiles (#36 joined with #35)

**Result.** With the native backend, Blood passes **11,266 of 14,664** frozen Osaka cases (76.8%). The other **3,398 are `unsupported`**. None failed, crashed or went missing. The [#36 report](report.md) and the [#35 report](../precompiles/report.md) keep their own counts. This approves nothing.

| Compared by stable key with | Kept pass | Unsupported to pass | Still unsupported | Lost |
|---|---:|---:|---:|---:|
| First #36 run (7,878) | 7,878 | 3,388 | 3,398 | 0 |
| #35 on main (9,758) | 9,758 | 1,508 | 3,398 | 0 |

- **New only in the join:** 173 cases, 148 type 4 and 25 type 0.
- **Types 3 and 4:** 710 of 712 and 763 of 803 pass. The other 42 stop at creation or `SELFDESTRUCT`.
- **Without the backend:** 7,878 pass, and `full.jsonl` is byte-identical to the first #36 run.
- **REVM:** every type 3 and 4 case and every case new since the first #36 run, 4,755 in all. 4,438 accepted replies are equal, output included. 275 refusals agree on status only. 42 are unsupported. Differences: 0. REVM shares the precompile library, so this says nothing about precompile arithmetic. The fixtures check that.
- **Still unsupported:** contract creation 2,150, `CREATE` 564, `CREATE2` 383, `SELFDESTRUCT` 296, precompile rounds 5.

## What was joined
- `3ad73b4` (#36) and `fd9f63f668965c4d98600a6ecddea5e0c26d3330` (main) make merge `765a896421a89039b9bfafc891901a7d33bb9afe`. Four files conflicted: `blood.md`, `call_gas`, `tx_transition` and `tx_validate`.
- **Rule:** only the called address can be a precompile. A delegation to one runs empty code and never asks the backend. A pending request undoes the authorisations, so the next run applies them once.
- `tx_validate` now uses the shared `is_precompile`. The #36 constants are explicitly `priv`.
- **Review fixes:** [host-api.md](../../docs/host-api.md) covers delegation, and the #36 report lists every reversed expectation.

## Red and green
`native_delegation_tests.blood` adds four tests. They passed on the first merged build, so mutants supply the red. Sending the delegate's address to the backend fails 1 of 4 tests, both for nested calls and for the root call.

## Checks
| Check | Result |
|---|---|
| `blood check`, `blood lint`; `blood test` on VM, native release and dev | Clean; 283/283 each |
| `verify.sh` with native binaries | 242 run, 233 passed, 9 skipped. Kit 10/10 |
| `verify.sh` with a bare environment, as in CI | 242 run, 170 passed, 72 skipped. Kit 10/10 |
| Typed, bridge, execution and driver tests; `transaction_test` | 31/31, none skipped; 94/94 |

## Replay
The native corpus takes about 41 s with 4 jobs. Toolchain and host are those of the #36 report. The backend is #35's binary, not rebuilt.
```sh
. ~/sprint/env; S=~/sprint
for x in bevm_tx:bevm-tx eth_tx:eth-tx eth_trie:eth-trie; do blood build ${x%:*}.cli.main --release -o $d/${x#*:}; done
export TX=$d/eth-tx BEVM_TX=$d/bevm-tx TRIE=$d/eth-trie NATIVE_PRECOMPILE=$S/pc-target/release/native-precompile
BASE=$S/merged35/full.jsonl bash evidence/precompiles/run.sh NEW --jobs 4       # exit 0: nothing got worse
python3 -B evidence/precompiles/score_diff.py $S/merged36/final/full.jsonl NEW/full.jsonl
bash evidence/osaka-execution/run.sh NEW/plain --jobs 2                          # exit 1: unsupported cases remain
python3 -B evidence/typed-execution/compare.py $S/corpus29 $S/merged36/final/full.jsonl NEW/full.jsonl NEW/compare.json $S/state-target/release/state-reference -- \
  $S/txenv/bin/python -B adapters/state/blood.py --timeout 60 --decoder $TX --engine "python3 -B adapters/precompile/bridge.py --engine '$BEVM_TX --native' --backend $NATIVE_PRECOMPILE --timeout 55"
```

## SHA-256
- `bevm-tx` `1bbad14e27c97b22314e3a57892316affa0d35ff49ce5b0486d36b80bf109e8e`, `native-precompile` `e6bc844680ff5675e0dc918b6d2ff8bdb1845ce937f37ebc854509de0e423153`
- `full.jsonl` `8db76128d7235ad7a934cbd9ba37dea77254292ea111a41d2b9af2a110b3f70c`, `compare.json` `2669dfa5f6869dfd0beb2e40a48cc83cad933758d7ed5ff5e00294430f736911`
- Baselines: #36 `6774480e72f71b49d8069e00d64fa44dd31416543245a3be06f5997ae5c5b9ae`, #35 `e627cbdd1e1df69ed06947d72795abbab6067fa98832f00da9a97afcafd31bf2`
- Host `runs/evm-sprint/evidence36.tgz` `c3c3d6d212e5fcd090ae72a4edb94d5f97e005a4cbf3d2f03d821330536715f1`, retained by the host. `/tmp/evidence36j.tgz` `4edaf11312712c6c30320cb0d92c84cb94cf88c451a96a8cec979b10e8670275`, for the host to save as `runs/evm-sprint/evidence36j.tgz`.

**Pending:** independent clean checks, host PR and CI, reviews and any gate approval. **Open:** creation and `SELFDESTRUCT` (#34), and the five round-limited cases. Join wall: about 6 minutes from 03:19:17 UTC. Cost and tokens are unavailable.
