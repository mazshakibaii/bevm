# Amsterdam state corpus (#88)

**Question.** Can the harness freeze and score every Amsterdam `state_test` in the pinned EELS release, and where do pinned REVM and BEVM start?

**Answer.** Yes. REVM passes **16,896 of 16,907**, including all 15,872 accepted transactions. BEVM passes **0**. It reports every case as `unsupported`, because it runs Osaka only. **No Amsterdam support is claimed.**

## Results

| Check | Expected | Observed |
|---|---:|---:|
| Fixtures, files, variants | 16,907 / 2,719 / no published variant total | 16,907 / 2,719 / 16,907, no fixture unsupported |
| Python trie against EELS roots and log hashes | 16,907 | 16,907 |
| Accepted cases, REVM | 15,872 | 15,872 pass, including gas, status, logs, allocation and root |
| Invalid cases, REVM | 1,035 | 1,024 pass, 10 fail, 1 `unsupported` |
| All cases, BEVM's signed program | 16,907 `unsupported` | 16,907 `unsupported`, "fork is not Osaka" |
| Second Amsterdam freeze | Identical files | Identical files |
| Osaka freeze with the changed tools | Files identical to the recorded corpus | Identical |
| Osaka score, REVM with the changed adapter | 14,661 pass, 2 fail, 1 `unsupported` | The same |

**REVM's 11 non-passes.** EELS refuses all of these transactions. None is excused, and [summary.json](summary.json) has the keys.

| Cases | REVM | Cause |
|---:|---|---|
| 5 | Accepted | A gas limit above 4,294,967,295. EIP-8037 now refuses it. REVM v120 has no such check |
| 3 | Refused, `gas floor … exceeds the gas limit (16777216)` | The larger of the intrinsic gas and the calldata floor is above the execution limit, which EELS calls `INTRINSIC_GAS_TOO_LOW`. In `b1e68b767d225f9b` it is the floor, in the other two the intrinsic gas. REVM words both like an ordinary floor error, and the reason table reads them so |
| 2 | Refused, `unexpected length` | A blob or authorization transaction without a recipient. The decoder's message is too generic to map, as in Osaka |
| 1 | `unsupported`, `overflow` | A gas price that the adapter cannot represent, as in Osaka |

So on these rules EELS is the reference, not REVM.

**Negative controls.** `corpus_fault.py` spoiled case `f168c237e29edc6e` in the 18-case `amsterdam/eip7843_slotnum` group, which passes whole unspoiled. `gas`, `post`, `logs`, `status`, `unsupported`, `missing` and `crash` each scored 17 and exited 1.

## Is this release final enough?

Checked on 25 December 2026:

- `tests@v21.0.3` is the newest full EELS release, and the parity kit already pins it.
- All Amsterdam EIPs listed in EIP-7773 are in Last Call.
- Since the release tag, `src/ethereum/forks/amsterdam` in EELS has changed only in comments, up to `a7c0f8f66608c9c4d0f0a77a03abfdb3754adb58` of 23 December.
- EIP-7773 gives no mainnet time yet. Check all four points again before claiming support.

## Inputs and pins

- **Base** `04b006199222caf2509902e7311477bae17ea56e`, plus the change that adds this report. BEVM's program was built with `standalone/build.sh` at `f40a9ce`, whose engine is the same as the base.
- **EELS** `tests@v21.0.3`, `fixtures.tar.gz` SHA-256 `46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24`.
- **Corpus SHA-256:** inputs `ae4fb9d495727f66ffbb1978c42bdc5b2a139787b3d4de7ae61e7e4c1eba90d2`, oracle `ac95118c1017d4cc78d19b9d5e5d33a5dea96ed33fd17fe8bac81e6e567a691b`, manifest `91d12c670d10735156da0b15ef20aff6ef16c1d634dabac18a673980883f5602`.
- **REVM** v120 `6b2e655b91f21c3a21770bed78def5b379ed1d17`, rustc and Cargo 1.97.1. **Blood** 0.0.22.
- **Host:** Linux x86-64, Python 3.13.

## Replay

[EVM replay](../../docs/evm-replay.md) prepares everything under `$S`, with this corpus as `$S/amsterdam`.

```sh
ROOTS="$S/stateenv/bin/python -B adapters/state/roots.py"
python3 -B adapters/state/corpus_freeze.py freeze $S/fixtures.tar.gz $S/new-corpus --fork Amsterdam
python3 -B adapters/state/corpus_freeze.py check $S/new-corpus --roots "$ROOTS"
python3 -B adapters/state/corpus_score.py $S/new-corpus --pins evidence/amsterdam-corpus/summary.json \
  --engine $S/state-target/release/state-reference --roots "$ROOTS" \
  --reasons adapters/state/revm/reasons.json --reasons adapters/state/corpus_reasons.json --out full.jsonl --summary full.json
```

For BEVM, name the program from [the standalone guide](../../docs/standalone.md) as `--engine` and leave out `--reasons`.

## Limits

- Each case is one transaction. Rules about whole blocks are not covered: block access lists (EIP-7928), block gas totals (EIP-7778) and builder requests (EIP-8282).
- The fixtures publish no return data, and no split between ordinary gas and state gas. This score can't show an error in either.
- The score can't show a wrong blob fraction. Osaka's fraction in the REVM adapter gives the same 16,896 passes. A test of the adapter covers the value, 11,684,671.
- The transactions all use chain 1.
- One machine. CI prepares the corpus but scores no engine on it yet.

**Next decision.** None for the owners. #89 to #92 add the rules, and #93 adds this corpus to the release checks.
