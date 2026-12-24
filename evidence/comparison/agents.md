# Matched builds and maintenance (#45)

Can the same agent model build and then change two small CLI models in Blood and in Rust, and what does each cost? There is one session per cell, so this cannot show that either language is better. It is not a controlled L06 result and gives no gate approval.

## Agent time

Times come from the dispatching host and the agents ([agents.json](agents.json)). Token counts and billing are unknown.

| Entry | Task and language | Build | Change | Main source lines added/removed by the change |
|---|---|---:|---:|---:|
| ab | A, Blood | 58.0 s | 19 s, with setup | 5/3 |
| ar | A, Rust | 38.6 s | 11 s, with setup | 5/0 |
| bb | B, Blood | 62.0 s | 31 s, with lint | 10/1 |
| br | B, Rust | 31.7 s | 10 s | 4/2 |

All sessions used Claude Opus 5.6 in parallel on one shared machine, in separate clones. Agents were told not to read each other's files, but they shared a user and machine, so access was not blocked. Each maintenance session changed A, then B, with the languages swapped. Each change passed on the first attempt after a failing test.

## Verdicts

| Check | ab | ar | bb | br |
|---|---|---|---|---|
| Stage 1, original hidden cases | 221/221 | 221/221 | 219/219 | 219/219 |
| Stage 2, original hidden cases, seeds 45, 46 and 47 | pass | pass | pass | pass |
| Stage 2, hidden cases for the change | 199/199 | 199/199 | 201/201 | 201/201 |
| Stage 2, public tests | 12+6 | 12+7 | 15+7 | 17+6 |
| Red control: unchanged program on the change cases | 11/199 | 11/199 | 9/201 | 8/201 |

Both evaluators passed a correct Python model and rejected every planted fault: 30 for the original rules and 8 for the changes.

## Release builds on the busy machine

The [comparison report](report.md#3-agent-work-and-builds) uses a rerun on a dedicated VM as its main timing ([dedicated.json](dedicated.json)). Its binaries have the same hashes. The figures here are kept for comparison.

Three rounds at `c58c567`, median (range), from [builds.json](builds.json). It also holds tool versions and hashes.

| Entry | Empty caches | Repeat, nothing changed | Binary bytes |
|---|---:|---:|---:|
| ab | 2.13 s (2.09 to 4.58) | 1.17 s (1.04 to 1.62) | 223,496 |
| ar | 0.37 s (0.26 to 0.39) | 0.45 s (0.23 to 0.54) | 344,928 |
| bb | 2.47 s (2.07 to 2.69) | 0.014 s (0.011 to 0.027) | 219,400 |
| br | 0.29 s (0.24 to 0.29) | 0.26 s (0.22 to 0.27) | 343,960 |

Every build of an entry gave the same bytes. A further `strip` removed 0 bytes from Blood and 8 from Rust, and the stripped programs got the same verdicts.

## Limits

- An empty Blood store also rebuilds Blood's standard library. Rust's ships compiled. The clean times therefore measure different work.
- `ab/build.sh` makes a new empty store on every call, so its repeat still compiles. `bb` reuses its store. Both Rust scripts call `rustc` directly, which always compiles.
- `ab` and `ar` pin themselves to CPUs 0-5. The study pins all four the same way. The host was shared, with load 15 on 8 CPUs at the start, so small time differences mean nothing.
- Rust binaries include its standard library and need libc and libgcc_s. Blood binaries need only libc.
- `ar` uses edition 2021 and `br` 2024. Rust programs abort on an unknown command. The Blood programs do not reject one. Invalid input was out of scope and was not judged.
- Session times include different optional work: `ab` ran extra random tests and `bb`'s change ran lint. Agents read different amounts of the handover.
- The same model wrote the programs and the evaluators, so shared misreadings are possible.

## Integration changes

- The judge and study read a private environment file. They now use the caller's environment. The study also defaults to CPUs 0-5, records tool hashes and judges the stripped binary. `test_portable.py` failed before the change and passes after it.
- `CHECK` in `judge.sh` selects the evaluator. Both `check.py` files, the submissions and the edits are unaltered.
- `edits/test_check.py` was added as a red control.
- One `bb` build failed when two judge runs shared a Blood store ("source was superseded by a newer owner"). This was a host error. It passed with its own store. Do not run judges in parallel on one store.

## Reproduce

Needs Blood 0.0.21, Rust 1.97.1 and Clang 18, for example from `tools/evm/prepare.sh S`. These runs used an equivalent local environment, not a fresh `prepare.sh`.

```bash
# Stage 1: original programs. The study takes about a minute.
git worktree add ../stage1 c58c567 && cd ../stage1 && . "$S/env"
python3 -B experiments/comparison/judge/test_portable.py
python3 -B experiments/comparison/judge/test_check.py
python3 -B experiments/comparison/judge/study.py /tmp/builds.json --samples 3 --cpus 0-5

# Stage 2: changed programs, from the root of a checkout of slice/45
. "$S/env"
bash experiments/comparison/judge/judge.sh
CHECK=$PWD/experiments/comparison/edits/check.py bash experiments/comparison/judge/judge.sh
python3 -B experiments/comparison/edits/test_check.py
```

## Prompts

<details><summary>Task and change text given to the agents</summary>

> A. Synthetic EIP-1153 transient storage, 4 integer slots initially 0. Single argument consists solely of concatenated commands. Wsv sets slot s=0..3 to v=0..9. Rs reads slot s. B opens nested child, C commits to parent, D rolls back including committed descendants. X resets ALL transient storage to 0 at top level only. Output a single line of consecutive decimal digits for every R in order, or '-' if no reads. Example W07BW09R0DR0XR0 gives 970.
>
> B. Synthetic EIP-2929 account-access warmth, 8 account IDs (0..7), only 0 initially warm. Single argument of concatenated commands. Ai charges 2600 for cold or 100 for warm then marks account i warm. B opens nested child, C commits warmth, D rolls back child warmth including committed descendants. Gas spent NEVER rolls back. X resets warmth to initial set at top level only, gas remains cumulative. Output one line of decimal total gas for the whole argument (0 if no accesses). Example A0BA1DA1A1 gives 5400.
>
> Valid ASCII only, 1..96 commands, maximum 4 child levels, all scopes balanced. No need to parse invalid input. No external dependencies. Task is a standalone CLI model, not an engine patch. Binding: ./build.sh ABS_OUTPUT_PATH from your submission directory (tool environment already sourced). Writes a single executable called at ABS_OUTPUT_PATH accepting one argument, exit 0. Include an executable small public test script. Use release flags and portable shell; no prebuilt binaries. NO engine/library reuse. No hidden file access. No prose deliverable.
>
> Change A: add Ts for TAKE, append current slot s digit just like Rs then set it to 0, respecting child rollback and commits. W07BT0DR0 yields 77. Change B: add Qi to query account warmth charging 100 if warm or 2600 if cold WITHOUT warming the account. Q1Q1A1Q1 yields 7900. Synthetic rules, not new EVM opcodes. Keep all other behavior, interfaces and old tests.

</details>
