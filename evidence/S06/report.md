# S06 · Do ordinary contracts settle the S01 trade?

24 December 2026 · [#6](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S06.md) · base d0f84a9, which contains the S01 evidence (09e3029, 6c49281, ecaf31a) · about 0.03 person-days of worker time at 8 h/day including setup, failed checks and review fixes (cap 2). Host review time is not included.

**Yes, for the atomic exchange on one ledger.** One call moved 100 TEST to Bea and 100,000 pence to Sam. A payment that failed after delivery had run undid both. Replays, changed terms, expiry, competing successors and a lost reply never moved an asset twice. No tested requirement needs a new VM. Reservation, finality, recovery and field-level disclosure remain open, so this does not close G5.

## Recommendation

Default to contracts and take this shape into D01–D03. Settle through `attempt()`, or accept that a plain revert is not a disposition: after a revert the same ID can still settle once the cause clears. Build reservation first in D02. Compare the [fixed host command](host-command.md) in D03 only on the same instructions. **G5 stays open** for its named owners.

## What ran

[Dvp.sol](../../experiments/dvp/contracts/Dvp.sol) has two issuer-controlled test assets and one writer-only settlement contract with two entry points.

- `settle()` commits both legs or reverts. A revert leaves no log and leaves the ID unused.
- `attempt()` makes the same transition but records seven business failures as terminal: stale parent, expired, not granted, fill already settled, frozen, insufficient balance, insufficient allowance. Everything else propagates, including panics, malformed terms, out-of-gas and empty returndata.

The [runner](../../experiments/dvp/runner/src/main.rs) sends 159 unsigned transaction requests, 7 for setup and 152 over 29 scenarios, to in-memory REVM 43.0.3, the kit's pinned commit 6b2e655b. **158 executed** (131 success, 26 revert, 1 halt) and **1 was refused before execution** for a used nonce. The [harness](../../experiments/dvp/harness.py) encodes and decodes with its own Keccak and ABI code. No key, signature, network or value is involved.

| Evidence | Content |
|---|---|
| [failure-matrix.md](failure-matrix.md) | Each injection, both assets, logs, gas and nonce, toy comparison, remaining requirements |
| [traces.json](traces.json) | Raw receipts, balances, fees, nonces and call frames, including logs in reverted frames |
| [pyevm.json](pyevm.json) | Status, gas, nonce and output/log digest per request from the second engine, and the library Keccak digest |
| [host-command.md](host-command.md) | Sketch of the restricted alternative |

## Results

- **Expected values are independent.** Balances come from the S01 table. Addresses, terms hash, heads and the event topic were calculated with eth-abi, rlp and eth-hash. The success receipt is checked as raw topics and data, then decoded.
- **Two engines agree on all 159 requests.** For the 158 executed, py-evm matches status, gas used, the sender's nonce afterwards, return data or created address, and logs. For the refused one it matches the refusal, zero gas and the unchanged nonce. Balance and record views, beneficiary fees, halt reasons and call frames were read from REVM only. py-evm stops at Prague, so this does not test Osaka rules.
- **The offline Keccak matches a library.** The cross-check compares it with `eth_hash.auto.keccak` on all 50 distinct preimages behind the scenario addresses, terms, heads, selectors and topics, and stops on any difference. [pyevm.json](pyevm.json) keeps the library's digest, which the standard-library tests recompute offline. Other inputs are not covered.
- **The delivery leg really ran.** In both second-leg failures the trace shows TEST returning success and emitting its Transfer before payment reverted. The receipt has no logs.
- **Tests notice wrong contracts.** All 13 single-line mutants fail the tests and the unmodified control passes.

### Failures and fixes

1. The first test failed because nothing existed.
2. Host review found that a zero ID collides with the "unsettled" sentinel in `fillSettledBy`. Reproduced: a zero ID settled. Zero IDs and fills now revert before any lookup.
3. Host review found that `attempt()` caught everything. Reproduced: an overflow, a wrong policy and an asset returning `false` each consumed the ID as `Rejected`. The allowlist fixes all three.
4. One of my assertions counted call frames and was wrong for a replay through `attempt()`. It now checks that no asset is called.

## Can ordinary contracts meet every hard requirement?

None of these gaps is evidence for a native guest, because a guest on the same host would inherit them.

| Gap | Why a contract alone cannot close it |
|---|---|
| Confidential fields | Calldata, logs and storage are readable by anyone with node access. Needs access control at the node, or another ledger |
| Finality and lost storage | A contract cannot prove its block is durable, fence a writer or restore a node |
| Cash on another ledger | One call cannot make two independent ledgers commit together |
| Refusals before execution | A bad nonce leaves no receipt. The client must keep that record |
| Reason for a plain revert | A reverted frame cannot store anything. `attempt()` avoids this at 299,977 gas for the frozen case against 183,894 |

## Shortcuts and limits

- **No signatures.** The runner states the sender. Grants are calls from each party's address, so key custody and authentication are untested.
- **No holds.** The "both reserved" stage in S01 was not observed. Sam could spend 40 units after granting.
- **Fields.** Participant nonces are replaced by a one-time ID inside the granted terms hash. Parent P0 and the head are instruction hashes, not state roots.
- **Time.** The harness sets the block timestamp to the S01 tick. On a real chain the block producer influences it.
- **Lost reply and crash.** The client ignores a result. No process was killed and no storage was lost.
- **Trust.** One writer, one pinned asset pair and honest issuers. `attempt()` believes the errors these assets report. Submitting before both grants exist burns the ID.
- **Assets** are minimal test tokens. Fee-on-transfer, callback and upgradeable tokens were not tried.
- **Rejected inputs** outside the listed scenarios are untested. There is no fuzzing, formal check or audit.
- **Gas** describes this prototype, compiled with `--optimize --optimize-runs 200` and not tuned by hand. It is not a price, benchmark or throughput result and says nothing about BEVM parity.

## Reproduce

From the root on x86-64 Linux with curl, jq, cargo, Python 3.11+ and uv. Observed with rustc 1.97.1, Python 3.12.3 and solc 0.8.39 (checksum in the script). The build took 29 s on 4 cores.

```bash
export DVP_WORK=$HOME/s06
bash experiments/dvp/build.sh && git diff --exit-code experiments/dvp/artifacts.json
DVP_RUNNER=$DVP_WORK/target/release/dvp-runner python3 -B -m unittest tests.test_dvp -v  # 26 tests, live replay equals traces.json
python3 -B experiments/dvp/mutants.py
uv venv -p 3.12 $DVP_WORK/venv && uv pip install --python $DVP_WORK/venv/bin/python -r experiments/dvp/requirements.txt
$DVP_WORK/venv/bin/python -B experiments/dvp/crosscheck_pyevm.py | cmp - evidence/S06/pyevm.json
bash tools/ci/verify.sh
```

`verify.sh` passed with 30 repository tests, 10 kit tests and 10,000 toy traces. It needs no EVM: it checks the committed traces and **skips the live replay**. CI therefore does not prove that the traces still match the contract. Run the second command for that.

Opcode traces have one file for each of the 152 scenario requests. The file for the refused one is empty. They are outside Git. The host reports copying the archive to its private, ignored `runs/S06/home_user/s06/dvp-opcodes.tar.gz` and verifying it (659,533 bytes, SHA-256 `afdf1a687c8f5e0b6252565198f48166dc6099d79490baec3fd7709f66ee7a30`). To regenerate, set `DVP_OPCODES` to an existing directory and run `python3 experiments/dvp/harness.py run $DVP_WORK/target/release/dvp-runner`.
