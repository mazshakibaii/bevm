# BEVM parity kit

**Start with [BEVM-Handover.md](BEVM-Handover.md)** for the three-product strategy, ten-person-day discovery plan, G0–G8, settlement design and engineering backlog. Open [BEVM-Checklist.html](BEVM-Checklist.html) locally to search 105 items, the decision criteria, six language controls, 256 byte values, 18 precompiles, 2,203 source paths and fork history. The 79 earlier work IDs are preserved. Export old marks before moving the file. Import accepts matching prior-release JSON. Review marks are distinct from evidence and approvals.

## Pick a starting point

| Job | Where to begin |
|---|---|
| Decide what to build | S01–S08 in `data/roadmap.json` and `evidence/targets.template.md`. Copy `evidence/decision.template.md` per gate. |
| Exercise the kit today | Run the unit tests and `python3 -B tools/settlement_model.py`. The model checks 10,000 toy traces with two potentially valid successors. It has no signatures, distributed consensus or prover. |
| Implement BEVM | Start with the frame contract below, `data/smoke.jsonl` and `tools/parity.py`. Then consume the official fixtures. |
| Compare Blood and REVM | Follow [docs/Benchmark.md](docs/Benchmark.md). Use `data/baselines.json`, `tools/bench.py`, `evidence/run.template.json`, `controls.csv` and `workloads.csv` under `evidence/`. |
| Decide on Beth | Work through offline B items and G4 before N items. |
| Decide on BloodVM | Complete D01–D03 first. Keep native execution off until G5 allows research, then shadow before G7. |
| Choose finality | Compare F01–F05 and sign G6 for the chosen route. A proof alone cannot order two valid competing transitions. |

The kit supplies an implementation backlog, reference catalogue, local frame tests and Python tooling for CI. The Blood runtime, fixture adapters, external release archive and Ethereum node remain separate. Python 3.11 or newer is sufficient for the tools here. No Python packages are required.

## 1. Check the harness

From the unpacked directory run

```sh
python3 -B -m unittest discover -s tests -v
```

These tests check catalogue counts, archive verification, selection, duplicate detection, smoke result comparison and missing-result handling on small synthetic inputs. They also check the roadmap, model, controls, benchmark validation, sample order and error handling. No native engines or timing results are bundled.

## 2. Implement a tiny frame adapter

Read one JSON object per line from stdin until EOF. Execute each case independently in a fresh, non-static Osaka frame at an ordinary contract address, starting at PC zero with empty stack, memory, calldata, return data and state. The given integer gas is the frame budget. Exclude transaction costs. Write one JSON object per input to stdout, no other stdout logs. Lowercase byte strings include the 0x prefix. The tool supplies only inputs. For example

```json
{"id":"exact-42","fork":"Osaka","code":"0x602a5f5260205ff3","gas":16}
```

A correct response is

```json
{"id":"exact-42","status":"success","gasLeft":0,"output":"0x000000000000000000000000000000000000000000000000000000000000002a"}
```

Use status `success`, `revert` or `exception`. A host error or unimplemented handler must fail the run. Keep invalid opcode handling distinct from a missing implementation. A simple adapter can read all inputs, then write its outputs. Use an actual executable path in place of the illustrative path below once you have built it.

```sh
python3 tools/parity.py smoke -- ./build/bevm-frame
```

The 235 project-authored vectors cover all invalid bytes, all PUSH/DUP/SWAP widths, selected stack and gas boundaries, CLZ, memory and simple control flow. Check exact causes of exceptional halts separately in VM unit tests. The smoke protocol compares status, remaining gas and output. The vectors have been checked with a separate limited evaluator, without an official client run. They are distinct from upstream Ethereum fixtures.

## 3. Inventory the official tests

The public [release](https://github.com/ethereum/execution-specs/releases/tag/tests%40v21.0.3) has a 944,748,649-byte archive. Its size, SHA-256 from the [release metadata](https://api.github.com/repos/ethereum/execution-specs/releases/tags/tests%40v21.0.3), source revision and per-format counts are in `data/release.json`. Download once on a machine with GitHub access. The tool verifies the compressed file before reading the embedded `.meta/index.json` and leaves its contents in place. Allow a few GB of RAM for the full JSON index.

```sh
curl --fail --location --output fixtures.tar.gz 'https://github.com/ethereum/execution-specs/releases/download/tests%40v21.0.3/fixtures.tar.gz'
python3 tools/parity.py inventory fixtures.tar.gz
python3 tools/parity.py inventory fixtures.tar.gz --fork Osaka --format state_test --out osaka-state.jsonl
python3 tools/parity.py inventory fixtures.tar.gz --fork Osaka --format state_test --match eip7939 --out clz.jsonl
```

Omit filters for all records. Use an exact fork label from the first report. Rerun for each format. `--match` is a development shortcut and never a release gate. Each manifest needs a fresh output filename. Archive the printed manifest hash. The command rejects an unexpected full-archive count, unknown fork selection, missing row identity, duplicate identity or empty selection.

The tool reads the [EELS index schema](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/packages/testing/src/execution_testing/fixtures/consume.py). The manifest adds an opaque key to each upstream entry. A test file may hold many records. Select the fixture by `json_path` and `id`. Use an extracted copy of the verified archive for actual execution, or the upstream [fixture cache](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/running_tests/consume/cache.md). Preserve grouped pre-allocations where required. Source file names in `data/sources.json` describe all `tests/**/test_*.py` paths in the pinned source tree, including benchmarks and utilities. Use those paths for reading cases. Compute the denominator from the frozen fixture selection.

## 4. Implement fixture consumers and score evidence

The state and transaction runners are implementation tasks. Follow the [fixture models](https://github.com/ethereum/execution-specs/tree/391d8a05d5cb182542ac7e7330c858b6ee03f990/packages/testing/src/execution_testing/fixtures) for each format. Independently construct the actual results, then compare every required outcome, including any post-verifications. Use the original RLP bytes for invalid cases. Never rebuild an invalid transaction into a valid one. Use the [direct client](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/running_tests/consume/direct.md) tooling with supported clients to cross-check a failure. BEVM still needs its own adapter.

For each manifest record write one JSON line with its unchanged `key` and a `status` value from `pass`, `fail`, `unsupported`, `skip`, `crash`, `timeout` or `error`. Add actual/expected, variant, failure class, first divergent step and replay command as appropriate. Example with a placeholder key

```json
{"key":"<copy the exact manifest key>","status":"unsupported","reason":"State adapter pending"}
```

```sh
python3 tools/parity.py score osaka-state.jsonl results.jsonl
```

Exit 0 means every selected key has one passing record. Exit 1 means incomplete or failed. Exit 2 indicates malformed inputs or a harness failure. The scorer trusts the adapter's reported statuses. CI must protect the frozen manifest and expected outputs, verify its digest, require the prescribed list of runs, and archive build metadata, results and logs in a fresh directory per build. A hand-edited selection can produce a misleading pass. Never combine two builds or transport paths in one results file. Run independent comparisons even for cases where the final root agrees.

For a node, follow [Hive simulator documentation](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/docs/running_tests/hive/images/reference.md) and [RPC compatibility tests](https://github.com/ethereum/execution-apis/blob/main/docs-api/docs/tests.md). Pin releases, simulator images and the client configuration with the evidence.

## Provenance and limits

The fork table preserves the fixture snapshot with a separate [Geth v1.17.12 scheduling update](https://github.com/ethereum/go-ethereum/releases/tag/v1.17.12) for Amsterdam. Recheck network rules at the time of deployment.

Catalogue metadata is derived from [ethereum/execution-specs](https://github.com/ethereum/execution-specs/tree/391d8a05d5cb182542ac7e7330c858b6ee03f990), published under [CC0](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/LICENSE.md). See the versioned [instructions](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/src/ethereum/forks/osaka/vm/instructions/__init__.py) and [precompiles](https://github.com/ethereum/execution-specs/blob/391d8a05d5cb182542ac7e7330c858b6ee03f990/src/ethereum/forks/osaka/vm/precompiled_contracts/mapping.py). The pinned archive has not been run through this tool here. Validate that integration on the first CI run. Do not infer a pass count or mainnet readiness from the catalogue.
