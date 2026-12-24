# Signed transactions through Blood (#24)

**Question.** Does the Blood path give the right gas, status, logs, root and rejection for real signed Osaka transactions of types 0 to 2?

**Answer.** On the frozen 20-case sample: **16 pass, 4 unsupported, 0 mismatches.** The run exits 1 because of the four. Pinned REVM passes 20/20 on the same inputs. This is a hand-picked sample, not Osaka parity.

## Sample results

All 20 rows are in [results.jsonl](results.jsonl). The [manifest](../state-baseline/manifest.jsonl) predates every engine run and is unchanged.

| Fixture expects | Cases | Blood pass | Unsupported | Fail |
|---|---|---|---|---|
| Accepted: gas, status, logs, both hashes, full post-state | 12 | 8 | 4 | 0 |
| Refused with the named EELS exception | 8 | 8 | 0 | 0 |

- **Unsupported, `CALL` (`0xf1`):** `e6217898c50a7009` (refund_call_a), `cc84604a0b2d0b99` (revert_prefound_call), `1248759ffe16b9e6` (internal_call_hitting_gas_limit). **Creation:** `032a04587b0b16cf` (create_contract_sstore_during_init).
- **Refusals:** nonce too low and too high, nonce at maximum, insufficient funds (2), fee below base fee, and too little gas for type 0 (below the floor) and type 2. For type 2 the fixture allows either gas exception. Blood returns `INTRINSIC_GAS_TOO_LOW`.
- **By type:** type 0 has 10 passes and 4 unsupported, type 2 has 6 passes. The sample has no type 1.
- For the 8 accepted cases the full Blood replies also equal REVM's, including `output`, which fixtures do not publish.

## Hand-worked signed transactions

[test_state_exec.py](../../tests/test_state_exec.py) runs signed bytes through the real programs. The accepted replies also equal REVM's.
- A type 2 transfer (21,000 gas), and a legacy call that logs, stores and returns (43,534 gas).
- A type 1 call that clears a warm slot for a refund (23,405 gas).
- Refusals for wrong nonces, funds, creation, types 3 and 4, and `CALL`.

[tx_apply_tests.blood](../../core/bevm/tx_apply_tests.blood) checks that a wrong nonce, or `CALL` after a write and a log, leaves accounts, logs, warm entries and environment unchanged.

## Fault found and fixed

The validator took its order of checks from memory. EELS `391d8a05` checks gas cap, nonce maximum and priority fee before the block gas limit. Blood checked the nonce first and the priority fee last, so a transaction with several faults got the wrong reason. The new check failed first (164/165), then passed. The older test had asserted the wrong order and now follows EELS. No fixture or oracle value changed, and no sample case was affected.

## Boundary

`txbytes` → Blood decoder → **Python** signature recovery (`eth-keys`) → Blood validation, transition and frame → Python and Blood roots. Signature recovery is not Blood. Engines get `inputs.jsonl` only, and `oracle.jsonl` stays in the harness.

## Checks

Run in a clean clone at `ff6016816d3b5260fc7fec6019af26262b5af24e`. Later commits add only this directory.

| Check | Result |
|---|---|
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test`: `--engine vm`, `--engine native`, `--engine native --release` | 166/166 each |
| `tests.test_state_exec` (5) and `tests.test_state_blood` (7) | 12/12 |
| `tests.test_trie`, `tests/test_vm_hosted.py` | 7/7, 1/1 |
| `bash tools/ci/verify.sh` with binaries set | 186 run, 178 passed, 8 skipped, plus kit 10/10 |
| Frame smoke against REVM (merged tree) | 235/235 |
| Random frames against REVM, 2,000, seed 1 (merged tree) | 1,973 agree, 27 unsupported by both |
| [controls.sh](controls.sh), altered Blood replies: gas, status, post-state, log, reason, missing row | 15/20 and exit 1 each |

The 8 skips need benchmark binaries, private S05 pairs, a DvP runner or the Python trie, which ran separately. CI has no binaries, so it skips the end-to-end tests. One scoring rerun exited 2 because its output file already existed. It was repeated with a new file and gave the same rows.

## Inputs and environment

- **Merged:** validation `fb1c212`, transition `79a711a`, wire `d88e2e4`, driver `63df3a5`, on base `bdb7f3e`. No conflicts.
- **Data and binaries:** full SHA-256 in [checksums.txt](checksums.txt). EELS `tests@v21.0.3`. REVM v120 `6b2e655b` was prebuilt, not rebuilt here.
- **Toolchain:** Blood 0.0.21 (`ecd70744`), Clang 18.1.3-1ubuntu1, GNU ld 2.42-4ubuntu2.10, glibc 2.39-0ubuntu8.8, Python 3.12.3, eth-keys 0.7.0, eth-hash 0.7.1, rlp 5.0.0. `BLOOD_LIBLLVM` names libLLVM 20.1.2.
- **Native flags:** `blood build --release` defaults, `BLOOD_CPU` unset, `BLOOD_CC=clang-18`. The [#21 report](../state-baseline/report.md) lists the traced Clang and linker flags. They were not traced again.
- **Host:** Ubuntu 24.04, Linux 7.0.0-44-generic, x86-64 (AMD EPYC, 8 CPUs).

## Replay

From a clean checkout, with Blood set up as in [build.md](../../docs/build.md), build and score with the commands in [blood.md](../../adapters/state/blood.md). Expect exit 1 and 16/20. Then:

```sh
export S=~/sprint BEVM_FRAME=$PWD/bevm-frame REVM_FRAME=/path/to/revm-frame
blood check && blood lint && blood test --engine vm && blood test --engine native && blood test --engine native --release
TX_DECODE=./tx BEVM_TX=./bevm-tx STATE_REFERENCE=$S/state-target/release/state-reference OSAKA_CASES=$S/osaka \
  python3 -B -m unittest tests.test_state_exec tests.test_state_blood
bash evidence/execution/controls.sh ./tx ./bevm-tx ./eth-trie $S/osaka "$(mktemp -d)/controls"
blood build bevm.cli.main --release -o "$BEVM_FRAME" && python3 -B adapters/smoke.py "$BEVM_FRAME" "$REVM_FRAME" "$(mktemp -d)"
python3 -B tests/test_vm_random.py 2000 1    # count, seed
bash tools/ci/verify.sh
```

## Limits and gaps

- **Not run:** nested calls (#26), creation, precompile targets, types 3 and 4, delegated accounts, `BLOCKHASH` in range, non-zero excess blob gas. All are reported as unsupported. The other 14,644 Osaka state cases were not tried.
- Code starting `0xef0100` is unsupported at any length. EELS treats only 23-byte code as a delegation.
- Support is checked before validity, so an invalid creation reports unsupported. Signature and chain faults come before gas faults, unlike EELS. The decoder's replies have no id, so two swapped refusals would go unnoticed.

**Spend.** Issue wall time about 13 minutes from 02:24:20 UTC. Worker effort about 12 minutes in total from lane notes, plus about 7 for integration. Tokens and cost are unavailable. **Pending with their owners:** CI, host review, and scope, security and release approvals. **Logs.** The host downloaded and verified `runs/evm-sprint/evidence24.tgz`, SHA-256 `4945288378131c51bce806ca65cabb4f03f20fc0fa5429a4ee77f6e01835f652`. It is private and outside Git.
