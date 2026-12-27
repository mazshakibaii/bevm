# Planted faults and Geth in the nightly comparison (#142)

27 December 2026 · issue #142 · tested code `d101bf2` · Blood 0.0.24 · Geth v1.17.12 · synthetic data only

**Question.** How many [generated transactions](../../adapters/fuzz/README.md#every-night) does it take to find a fault in BEVM, and does the Geth adapter answer as the official tests say?

**Answer.** All 24 planted faults were found within the first 4,180 cases. Geth passes 83,544 of the 83,559 official fixtures. Of the other 15, 12 ask for a block hash that the input doesn't have, and 3 are refused under another name. Neither says how many cases a night on a GitHub runner reaches, because the workflow hasn't run there yet.

## Planted faults

One fault at a time in a copy of the engine, against REVM, with seed `night-1-1` and at most 10,000 cases. "First case" is the number of the first case that differs, counted from 0. For `early-failure-keeps-delegations` it was that case's follow-up with another gas limit.

| Fault on Osaka | First case | Fault on Amsterdam | First case |
|---|---:|---|---:|
| `authority-gets-no-refund` | 0 | `failed-call-pays-for-account` | 0 |
| `call-keeps-no-64th` | 2 | `failure-keeps-the-charge` | 1 |
| `log-survives-revert` | 5 | `code-hash-costs-nothing` | 11 |
| `memory-price` | 9 | `authority-write-paid-each-time` | 22 |
| `warm-slot-survives-revert` | 16 | `revert-burns-spilled-gas` | 26 |
| `warm-account-survives-revert` | 16 | `refill-skips-ordinary-gas` | 55 |
| `refund-amount` | 33 | `early-failure-keeps-delegations` | 96 |
| `static-not-inherited` | 66 | `transfer-to-itself-logs` | 105 |
| `selfdestruct-any-account` | 86 | `exchange-one-too-deep` | 214 |
| `create-keeps-no-64th` | 250 | `code-limit-of-osaka` | 449 |
| `delegation-costs-nothing` | 271 | `caller-gets-no-repayment` | 1,273 |
| `transient-survives-revert` | 4,179 | `selfdestruct-burns-balance` | 2,351 |

**The rarest need 4,180 cases on Osaka and 2,352 on Amsterdam**, and no other more than 1,274. A night with fewer cases on that fork can miss such a fault. The range in a night's summary says how many it had.

These are the known slips of [faults.sh](../../adapters/fuzz/faults.sh), which an [earlier report](../engine-fuzz/report.md#planted-faults) already found with another seed. So this doesn't measure how well unknown faults are found. The older forks have no planted faults.

## Geth on the official fixtures

`BUILD_DIR/geth` as the engine of [corpus_score.py](../../adapters/state/corpus_score.py), on the fixtures of the pinned release, each corpus checked against its recorded digests.

| Fork | Fixtures | Pass | Other |
|---|---:|---:|---|
| Frontier | 813 | 812 | 1 `unsupported` |
| Homestead | 883 | 882 | 1 `unsupported` |
| TangerineWhistle | 881 | 880 | 1 `unsupported` |
| SpuriousDragon | 961 | 960 | 1 `unsupported` |
| Byzantium | 2,332 | 2,331 | 1 `unsupported` |
| ConstantinopleFix | 2,525 | 2,524 | 1 `unsupported` |
| Istanbul | 2,652 | 2,651 | 1 `unsupported` |
| Berlin | 3,593 | 3,592 | 1 `unsupported` |
| London | 3,874 | 3,873 | 1 `unsupported` |
| Paris | 3,889 | 3,888 | 1 `unsupported` |
| Shanghai | 4,088 | 4,087 | 1 `unsupported` |
| Cancun | 11,578 | 11,577 | 1 `unsupported` |
| Prague | 13,919 | 13,919 |  |
| Osaka | 14,664 | 14,664 |  |
| Amsterdam | 16,907 | 16,904 | 3 refused under another name |

- **`unsupported`, 12:** the same test on each fork before Prague reads the hash of a block that the input doesn't have.
- **Another name, 3:** Geth refuses the transaction as the test asks, but says that the gas is below the floor cost and not below the intrinsic cost.

Geth's allocation is read back from its trie, and the harness computes the state root from it. The adapter doesn't compare Geth's own root.

## Failures

- **An earlier run**, in the working tree just after `eb9085c`, had the same first case for the two rarest faults. It is replaced by this one, because `d101bf2` changed which cases run again with another gas limit.
- **The first trial night with Geth** showed 36 differences on Frontier. The adapter, not yet committed, reported a contract that has no gas left for its code as a failure. `e78db8a` has it right.
- **`faults.sh`** built no fault with Blood 0.0.24 until `eb9085c`.

## Repeat it

After [preparing](../../docs/evm-replay.md) `$S`, from the checkout root:

```sh
. "$S/env"
GETH=1 bash adapters/fuzz/run.sh BUILD_DIR run NEW_DIR --cases 1        # builds the programs and tests the Geth adapter
bash adapters/fuzz/faults.sh BUILD_DIR FAULTS_OSAKA 10000 night-1-1 Osaka
bash adapters/fuzz/faults.sh BUILD_DIR FAULTS_AMSTERDAM 10000 night-1-1 Amsterdam
python3 -B adapters/state/corpus_score.py CORPUS --pins PINS --engine BUILD_DIR/geth --roots "$S/stateenv/bin/python -B adapters/state/roots.py" \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json --batch 256 --jobs 2 --timeout 560 --isolate 300 \
  --out OUT.jsonl --summary OUT.json
```

`PINS` is `evidence/amsterdam-corpus/summary.json` or a file of `evidence/older-forks-corpus`. Osaka needs no `--pins`. The score exits 1 where a case above isn't a pass.

**Environment.** A shared VM with 4 vCPUs (Intel Xeon), Linux 6.18 x86-64, Go 1.25.0 for Geth, Rust 1.97.1 for REVM. Other work ran beside it, so no time is given.

## Limits

- A fault counts as found if any reply differs. The comparison was with REVM alone, without Geth or the specification.
- Passing fixtures says that the adapter runs Geth correctly there. It says nothing about accounts that no fixture has, such as one with [only storage](../engine-fuzz/report.md#differences).
- The workflow itself has never run on GitHub: neither its schedule, nor its cache, nor the opening of an issue.

**Next decision.** Compare the first real nights' ranges with the rarest fault above, and change the time or the shares if they are smaller.
