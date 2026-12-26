# Watching a transaction (#86)

**Question.** Does an observer see the instructions that REVM sees, and does watching change nothing?

**Answer.** Yes, on every single transaction of both frozen corpora. On Osaka all **14,664** instruction traces are equal. On Amsterdam **16,902 of 16,907** are. The other five are transactions that the specification refuses and REVM runs. All 31,571 observed replies are byte for byte the unobserved ones, and every start has its end.

[rule.md](rule.md) says what is compared. It was committed as `da4e921`, before the first result. Afterwards only what the tools print in `steps` mode changed, and [explain.py](explain.py) was added.

## Results

| | Osaka | Amsterdam |
|---|---:|---:|
| Cases | 14,664 | 16,907 |
| Cases with instructions | 13,355 | 14,725 |
| Instructions | 12,671,416 | 13,713,272 |
| **Traces that differ from REVM in program counter, opcode, gas or depth** | **0** | **5** |
| Traces that differ in state gas | 0 | The same 5 |
| Starts and ends of calls and creations | 377,217 each | 429,805 each |
| Cases with a start that has no end | 0 | 0 |
| Logs, self-destructs | 452, 885 | 8,286, 850 |
| Observed replies equal to those of `bevm-signed` | 14,664 | 16,907 |
| Observed replies that pass against EELS | 14,664 | 16,907 |

## Every difference

`explain.py` walks both traces of each case that differs and gives each event that only one program shows a cause. None was left without one, and no instruction differs in a case that both programs run.

| Cases | What differs | By the specification |
|---:|---|---|
| 5, Amsterdam | REVM runs the transaction, and BEVM refuses it | `TX_MAX_TOTAL_GAS_LIMIT` is 2^32 - 1 (EIP-8037), and these ask for more. The fixtures expect a refusal |
| 72 Osaka, 73 Amsterdam | REVM doesn't show a `SELFDESTRUCT` to the account itself | The instruction succeeds. REVM's hook reads its last journal entry, and this leaves none for an account older than the transaction (EIP-6780) |
| 50, Amsterdam | REVM doesn't show a creation that is refused: 24 for the balance, 26 for the nonce | Nothing starts, so both readings hold. REVM shows them on Osaka. BEVM shows them on both, because the caller has to see the refusal |
| 9, Amsterdam | REVM shows a transfer log for a `SELFDESTRUCT` that can't pay | EELS charges first and makes the log after, so there is no log. REVM undoes it |
| 49, Amsterdam | REVM shows the transfer log of a call to a precompile that then fails | EELS makes this log and undoes it with the call. BEVM doesn't show it, a [limit](../../docs/adr/0015-observe-transactions.md#what-it-doesnt-see) |

## Cost for a run that nobody watches

Instructions per iteration with callgrind, for the workloads of `experiments/workloads`.

| Workload | Before | Now |
|---|---:|---:|
| `eth` | 12,125 | 12,036 |
| `transfer` | 40,472 | 40,330 |
| `swap` | 177,097 | 176,732 |
| `block` | not counted here, limit 12,987,209 | 12,974,996 |

## Limits

- The corpora hold single transactions. No system call, block or older fork was compared.
- A 64-bit hash stands for each trace, so an accidental match is possible in principle.
- Stack, memory and return data were not compared with REVM. The tests check them against values worked by hand.
- How much slower an observed run is was not measured.

## Replay

Needs the corpora that [EVM replay](../../docs/evm-replay.md) prepares under `$S`.

```bash
bash evidence/observed-transactions/build.sh DIR
for c in corpus29 amsterdam; do
  DIR/bevm-observe counts < $S/$c/inputs.jsonl > $c.bevm
  DIR/revm-observe < $S/$c/inputs.jsonl > $c.revm
  python3 -B evidence/observed-transactions/compare.py $c.bevm $c.revm > $c.txt || :
  cmp <(DIR/bevm-observe replies < $S/$c/inputs.jsonl) <(DIR/bevm-signed < $S/$c/inputs.jsonl)
done
```

For `explain.py`, run both programs with `steps` on the input lines of the cases that `compare.py` names. To score the replies, give `corpus_score.py` the engine `DIR/bevm-observe replies`. [call_tracer.blood](call_tracer.blood) is an example that uses only the public functions.

- **BEVM** `6bc1249`, **Blood** 0.0.22, **REVM** `6b2e655b91f21c3a21770bed78def5b379ed1d17`, both corpora from EELS `tests@v21.0.3`.
- **Scored rows SHA-256:** Osaka `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64`, Amsterdam `38b5732792f372a356eed3b69c0183bfa426eac88b2c0c1ff64250dea80dd17d`. These are the ones in [the parity report](../amsterdam-parity/report.md).
- **Host:** Linux x86-64, 4 CPUs shared with other jobs.

**Next decision.** The REVM side is an edit of a copy of `adapters/state/revm`. If traces should be compared for each release, it belongs there as an option.
