# State tests of the forks before Osaka (#104, #105, #106)

**Question.** Does BEVM pass every `state_test` that the pinned EELS release has for the 13 forks from Frontier to Prague, through both programs, and does Osaka stay as it was?

**Answer.** `bevm-tx` and `bevm-signed` each pass **51,976 of 51,988**. The other 12 are `unsupported`, because the test doesn't publish a value that it reads. None fails. Osaka still passes 14,664 of 14,664 and Amsterdam 16,907 of 16,907, and Osaka runs at most 0.2% more instructions than before. This is a result on frozen single transactions. It is not a claim about blocks.

## Results

Both programs give the same rows, byte for byte. The [frozen corpora](../older-forks-corpus/report.md) are those that pinned REVM was scored on.

| Fork | Cases | Pass | `unsupported` | `bevm-signed`, s | `bevm-tx`, s |
|---|---:|---:|---:|---:|---:|
| Prague | 13,919 | 13,919 | 0 | 83 | 426 |
| Cancun | 11,578 | 11,577 | 1 | 47 | 80 |
| Shanghai | 4,088 | 4,087 | 1 | 10 | 29 |
| Paris | 3,889 | 3,888 | 1 | 31 | 41 |
| London | 3,874 | 3,873 | 1 | 22 | 34 |
| Berlin | 3,593 | 3,592 | 1 | 17 | 22 |
| Istanbul | 2,652 | 2,651 | 1 | 7 | 18 |
| ConstantinopleFix (Petersburg) | 2,525 | 2,524 | 1 | 9 | 15 |
| Byzantium | 2,332 | 2,331 | 1 | 9 | 15 |
| SpuriousDragon | 961 | 960 | 1 | 2 | 5 |
| TangerineWhistle | 881 | 880 | 1 | 2 | 5 |
| Homestead | 883 | 882 | 1 | 2 | 5 |
| Frontier | 813 | 812 | 1 | 2 | 5 |
| **All** | **51,988** | **51,976** | **12** | **243** | **700** |

Of the cases that pass, 49,456 are accepted transactions and 2,520 are refused for the expected reason.

**The 12 `unsupported` cases** are one test, `tests/frontier/opcodes/test_blockhash_state_test_recency.py::test_blockhash_zero_in_window_control`, once for each fork from Frontier to Cancun. It reads the hash of block 0 at block 1. EELS chose that hash while it filled the test, and the fixture doesn't have it. They stay in the total.

**REVM passes 51,971.** The five more here are two gas prices above 128 bits, and three transactions without a recipient whose refusal the REVM adapter can't name. None of them is a wrong result from REVM.

## Osaka pays almost nothing

Instructions for each iteration, counted with callgrind on the same four workloads. Before is `fe2926a`, which this work starts from.

| Workload | Before | Now |
|---|---:|---:|
| eth | 11,999 | 12,017 |
| transfer | 40,366 | 40,290 |
| swap | 177,384 | 177,079 |
| block | 13,022,644 | 12,994,731 |

## Beyond the corpora

The release has few tests before Cancun, so two more checks look at combinations that it lacks.

**Tables from the specification.** The Blood tests hold which of the 256 opcodes exist on each fork, as bitmaps read from EELS. Prices, refunds, the 63/64 rule, code deposit, account creation and precompile prices are worked by hand from the EIPs for each step.

**Generated transactions against EELS itself.** The generator of `adapters/fuzz` on `feat/fuzz-amsterdam` made transactions for all 13 forks. EELS ran each one in Python, and status, gas, logs and the whole state were compared.

- 250 for each fork found no difference.
- 1,000 for each fork found **one, a mistake in BEVM**, on Byzantium. A call gave the empty account 3 some value and succeeded, and then its caller failed. BEVM deleted the account, and the specification keeps it. A test now has six such cases, seen failing first.
- After the fix that case agrees. So do **13,000 new ones**, 1,000 for each fork from another seed, and 1,500 that call account 3 often on SpuriousDragon, Byzantium and London.
- The first trial had two other kinds of difference. One was the generator's own mistake. The other is storage at the address of a new contract, where [ADR 0014](../../docs/adr/0014-forks-before-osaka.md) keeps EIP-7610. Those accounts were then left out.
- At most 10 of each 1,000 are `unsupported` in both, because they ask for a block hash. A [later run](../engine-fuzz/report.md#the-forks-before-osaka) compares 15,662 more with REVM too.

## Controls

| Control | Result |
|---|---|
| SLOAD costs 799 instead of 800 on Istanbul | 25 Istanbul cases fail |
| The refund of SELFDESTRUCT ends at Berlin instead of London | 89 Berlin cases fail |
| Frontier refuses a creation that can't pay for its code | 1 Frontier case fails |
| `gas`, `post`, `unsupported` and `crash` of `corpus_fault.py`, on Frontier and Cancun | Each fails its case for that cause |

## Inputs and environment

- **BEVM** at a local commit before it was joined with the Amsterdam work, so the counts above are from there too. `bevm-signed` of `100e001`, SHA-256 `f21a8d99a204069c4dd75d7db3a7febb13426051469207904153a220e588c3a7`, gives the same rows for all 13 forks in the release check. **Blood** 0.0.22.
- **Corpora:** pins in [older-forks-corpus](../older-forks-corpus/), from EELS `tests@v21.0.3`.
- **Programs SHA-256:** `bevm-tx` `5c344750974b79b1de748d97bb7b5bee91f00bde5d7da637f594fd43026b7c08`, `bevm-signed` `0322c82eb341c57dc7ab7f974689e67be5f73567c501ca03fd88f876da18f789`.
- **Host:** Linux x86-64 with 4 CPUs, shared with other jobs. Batches of 256 and 2 jobs, so the times are upper bounds.

| Fork | SHA-256 of the rows |
|---|---|
| Prague | `2c6a68c9140234a6c0d758fa15c5e6ab299309a19531bb5ed2387de43b8c91c1` |
| Cancun | `a9e1521303492b2817687c3dfede99f464d7340be37a712af326f3bb9c704518` |
| Shanghai | `6a10ba0cc75b8770300b6c62d958d794082d6cfd54e63994cc35c46a1d5a91dc` |
| Paris | `fece925ee9d07d1c2865509b01725e5736fdedc3a68f544b82769064d3d100be` |
| London | `6551df0fc21f3d4138148f4e4f5afa74c62ba76c63017744c035beacec8a0582` |
| Berlin | `b6476e1cb659c90c93b7c560bca693ac8d25a2197fe1cb8975f4e0f44f167a30` |
| Istanbul | `8e1b3f9a272c976dd9a6aaaf81c68b2f1f5b4824d513e9914930b6318b436660` |
| ConstantinopleFix | `2bf356ac25dc304b8652837ebe2c250102b835cc5b8ea38e2c380c8a13673b13` |
| Byzantium | `02ab9e0cf7ac3f9825e88e36a715e1793a6bceed265ea2aa255c6205e74fbac8` |
| SpuriousDragon | `1b34a89bab3fd308de3685dc8b90bf901669b2ce078f467e3c624e14f319c0a2` |
| TangerineWhistle | `4f963a196c4c40d4580e7b15d73931d0041cda2c19015c08dd857dec687dbac8` |
| Homestead | `899113ac414ff41f69086ab7614c23b13f0e6ff74466405c03d693b109aef16c` |
| Frontier | `8804a74d7740392154e6e42b8015c1eca9a5d475af0f00ed67b6727f24fe629e` |

## Replay

`prepare.sh` freezes the corpora, see [EVM replay](../../docs/evm-replay.md). For one fork, with a built `bevm-signed`:

```sh
python3 -B adapters/state/corpus_score.py CORPORA/berlin --pins evidence/older-forks-corpus/berlin.json --engine ./bevm-signed \
  --roots "$S/stateenv/bin/python -B adapters/state/roots.py" --batch 256 --jobs 2 --timeout 560 --isolate 300 \
  --out berlin.jsonl --summary berlin.json
```

It exits 1 where the unpublished block hash leaves one case `unsupported`. For `bevm-tx` the engine is [blood.py with the bridge](../../adapters/state/blood.md), and its two time limits have to be 250 s and 260 s. Prague has tests that need it.

## State from a source

The review of #112 found that a contract which `SELFDESTRUCT` deleted could read its old storage after it was created again, if a `StateSource` supplied the state. The corpora didn't show it, because each case is one transaction.

After the fix, a program ran a sequence for each of the 51,988 cases: its transaction, then 1 wei sent to each account of the state it starts with (at most 12), then its transaction again. It did so with all state loaded first, with a source, and with a source and one record for each transaction. Each step's success, gas, output and number of logs, and the final state, were compared.

| Engine | Cases | First transaction succeeded | Accounts of the starting state deleted | Differ with a source | Differ with records |
|---|---|---|---|---|---|
| Before the fix, `792c217` | 51,988 | 42,642 | not counted | 4 | 4 |
| After it | 51,988 | 42,642 | 1,880 | 0 | 0 |

The four are on Berlin, London, Paris and Shanghai. The state that is loaded first is the reference here, and the corpora check only its first transaction. The program isn't in the repository, and CI doesn't repeat the run. The tests in [`state_wiped_tests.blood`](../../core/bevm/state_wiped_tests.blood) keep the case itself.

### Empty accounts with storage

The second review of #112 found the same fault where EIP-161 deletes an empty account. Before that EIP, a creation could leave storage at an address without nonce, balance or code. If such an account was deleted and then paid, its storage came back.

After the fix, 6,000 generated worlds ran 3 to 7 transactions each on the 13 older forks, against EELS. They have such accounts, and contracts that are destroyed and created again. State was listed or from a source, each with and without records. All four gave the steps and the final state of EELS. The code before the fix, `c119dd8`, differed in 106 of the first 1,500. This program isn't in the repository either.

## Limits

- `bevm-tx` and REVM use the same precompile code. `bevm-signed` uses C libraries and gives the same rows.
- A generated case above can agree although the two refuse it for different reasons. The [later run](../engine-fuzz/report.md#two-faults-after-issue-109) compares the reasons.
- Blocks, rewards, ommers, receipts and the DAO fork are not covered. EELS writes a state root in the receipts before Byzantium. BEVM's receipt has only the fields it had.
- The older `GeneralStateTests` in `ethereum/legacytests` were not run.

**Release checks.** `standalone.sh` now replays all 13 with `bevm-signed`. `bevm-tx` shares the engine and stays out, because it takes three times as long.
