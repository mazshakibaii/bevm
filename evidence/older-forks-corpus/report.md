# State corpora of the forks before Osaka (#103)

**Question.** What does the pinned EELS release have for each fork before Osaka, and where do pinned REVM and BEVM start?

**Answer.** It has state tests for all 13 forks, from Frontier to Prague, **51,988** in all. REVM passes **51,971**, and none of the other 17 is a wrong result from it. BEVM passes **0**, because it refuses every fork before Osaka. **No support for an older fork is claimed.**

## Scores

| Fork | Cases | Accepted by EELS | Refused by EELS | REVM passes | Not passed | BEVM sample, all `unsupported` |
|---|---:|---:|---:|---:|---:|---:|
| Frontier | 813 | 806 | 7 | 812 | 1 | 6 |
| Homestead | 883 | 872 | 11 | 882 | 1 | 10 |
| TangerineWhistle | 881 | 870 | 11 | 880 | 1 | 10 |
| SpuriousDragon | 961 | 946 | 15 | 960 | 1 | 10 |
| Byzantium | 2,332 | 2,317 | 15 | 2,331 | 1 | 10 |
| ConstantinopleFix (Petersburg) | 2,525 | 2,510 | 15 | 2,524 | 1 | 10 |
| Istanbul | 2,652 | 2,637 | 15 | 2,651 | 1 | 10 |
| Berlin | 3,593 | 3,435 | 158 | 3,592 | 1 | 15 |
| London | 3,874 | 3,583 | 291 | 3,873 | 1 | 20 |
| Paris | 3,889 | 3,598 | 291 | 3,888 | 1 | 20 |
| Shanghai | 4,088 | 3,785 | 303 | 4,087 | 1 | 20 |
| Cancun | 11,578 | 10,984 | 594 | 11,575 | 3 | 24 |
| Prague | 13,919 | 13,125 | 794 | 13,916 | 3 | 28 |
| **All** | **51,988** | **49,468** | **2,520** | **51,971** | **17** | **193** |

Each fixture is one case on chain 1, and none was left out. The JSON file of each fork, such as [frontier.json](frontier.json), has the digests, the scores and the keys of the cases that don't pass.

**REVM's 17 non-passes.** None is excused.

| Cases | Forks | Result | Cause |
|---:|---|---|---|
| 12 | One each, Frontier to Cancun | `unsupported` | `test_blockhash_zero_in_window_control` reads the hash of block 0 at block 1. EELS chose that hash while filling the test, and the fixture doesn't publish it. Other test runners use `keccak256("0")` by convention. The adapter doesn't guess |
| 2 | Cancun, Prague | `unsupported`, `overflow` | A gas price above 128 bits, which the transaction decoder can't hold, as in Osaka |
| 3 | Cancun 1, Prague 2 | Refused, `unexpected length` | A blob or authorization transaction without a recipient. Refusing it is right, but the decoder's message is too general to match one EELS reason, as in Osaka |

**BEVM.** The sample is the `frontier/validation` group of each fork. The signed program answered all 193 cases with `unsupported`, "fork is not Osaka". It checks the fork's name before it reads the block, the accounts or the transaction, so the other 51,795 cases would get the same answer. They were not run.

## What the release has

- **Transition forks:** no state test carries a transition fork's name. 13 cases sit in transition folders and run before the change, so the release's index gives them to the earlier fork: 9 in `for_cancuntopragueattime15k` count for Cancun and 4 in `for_shanghaitocancunattime15k` for Shanghai. They are in the corpora.
- **Blockchain tests** have 253 more fixtures that cross a change up to Osaka: Paris to Shanghai 40, Shanghai to Cancun 60, Cancun to Prague 87 and Prague to Osaka 66. They are left out, because a state test is one transaction. There are none for a change before Paris.
- **Names it lacks:** Constantinople, which mainnet replaced with Petersburg in the same block, the DAO fork, and Muir, Arrow and Gray Glacier. The DAO fork moved balances once and the glaciers changed only the difficulty, so none has rules of its own for a transaction.
- **Few old tests before Cancun:** the tests ported from the older `GeneralStateTests` number 6,923 in each of Cancun and Prague, but only 207 to 587 in each earlier fork. The full older sets are in [ethereum/legacytests](https://github.com/ethereum/legacytests), under `Constantinople/GeneralStateTests` and `Cancun/GeneralStateTests`, which pinned REVM's own test script runs. They were not downloaded or opened here, so their format and counts are unchecked.

## Checks

| Check | Expected | Observed |
|---|---|---|
| Python trie against EELS roots and log hashes | 51,988 | 51,988 |
| Second freeze of all 13 | Identical files | Identical |
| Shanghai frozen alone, and all 13 through `prepare.sh --older` | Identical files | Identical |
| Osaka and Amsterdam frozen with the changed tools | Files identical to the recorded corpora | Identical |
| Osaka score, REVM with the changed adapter | 14,661 pass, 2 fail, 1 `unsupported` | The same |
| Amsterdam score, REVM with the changed adapter | 16,896 pass, 10 fail, 1 `unsupported` | The same |

**Planted faults.** `corpus_fault.py` spoiled one accepted case of `frontier/validation` in Frontier, Byzantium and Cancun. `gas`, `post`, `logs`, `status`, `unsupported`, `missing` and `crash` each cost exactly that case and exited 1.

**Wrong fork.** Each corpus below ran on REVM with the rules of the fork before it. That works only between forks with the same block fields.

| Corpus | Rules | Passes |
|---|---|---:|
| Homestead | Frontier | 657 of 883 |
| TangerineWhistle | Homestead | 600 of 881 |
| SpuriousDragon | TangerineWhistle | 51 of 961 |
| Byzantium | SpuriousDragon | 1,308 of 2,332 |
| ConstantinopleFix | Byzantium | 2,363 of 2,525 |
| Istanbul | ConstantinopleFix | 883 of 2,652 |
| Berlin | Istanbul | 542 of 3,593 |
| Shanghai | Paris | 2,599 of 4,088 |

The adapter's own tests cover all 13 steps from Frontier to Osaka. In each, one contract call uses different gas on the two forks, with values worked out from the EIPs.

## Time and size

Measured with other jobs running on 4 CPUs, so the wall times are upper bounds.

| Step | Cost |
|---|---|
| Freeze all 13 in one read of the archive | 93 s of CPU, 167 s of wall time, 578 MB of memory. Osaka alone took 96 s of CPU |
| Disk | 562 MB: Prague 236, Cancun 191, the other 11 together 135 |
| Score REVM, `--jobs 2` | Prague 308 s, Cancun 180 s, the other 11 together 383 s |

`tools/evm/prepare.sh` freezes them. It needed the option `--older` until BEVM ran these forks ([#102](../older-forks-parity/report.md)).

## Inputs and pins

- **Base** `9ab3340b8f117f79e34713307bbf8832363e19fa`, plus the change that adds this report. BEVM's program was built with `standalone/build.sh` from the base's engine.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **REVM** v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`, rustc and Cargo 1.97.1. **Blood** 0.0.22.
- **Host:** Linux x86-64.

## Replay

[EVM replay](../../docs/evm-replay.md) prepares `$S`. These corpora are under `$S/older`.

```sh
ROOTS="$S/stateenv/bin/python -B adapters/state/roots.py"
python3 -B adapters/state/corpus_freeze.py freeze $S/fixtures.tar.gz $S/new-older --older
python3 -B adapters/state/corpus_score.py $S/older/berlin --pins evidence/older-forks-corpus/berlin.json \
  --engine $S/state-target/release/state-reference --roots "$ROOTS" \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json --out full.jsonl --summary full.json
```

For the BEVM sample, name the program from [the standalone guide](../../docs/standalone.md) as `--engine`, leave out `--reasons` and add `--group frontier/validation`.

## Limits

- Receipts before Byzantium have no status. In the 3,494 accepted cases of the first four forks, the score can't show a wrong `success`. Gas, logs and state are still compared.
- REVM takes a recovered sender. The adapter, not REVM, applies the signature rules of EIP-2 and EIP-155.
- Each case is one transaction. Block rewards, uncles, withdrawals, system calls and the rules at a fork change are not covered.
- The fixtures publish no return data.
- The reasons for a transaction type before its fork were matched to REVM's wording after seeing it.

**Next decision.** None for the owners now. When a fork's rules are built, its corpus should become a required check in the same change.
