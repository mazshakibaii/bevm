# Transaction decoding on the frozen Osaka rows (#20)

**Question.** Can pure Blood code decode Ethereum transactions and give the exact upstream error for each malformed one?

**Answer.** Yes for the 94 frozen Osaka `transaction_test` rows: 94 of 94 match, with 0 missing, unsupported, crashed or timed out. This is decoding evidence on a narrow selection. It is not transaction execution or Ethereum parity.

## Inputs

| Input | Pin |
|---|---|
| Base commit | `84b92b4` |
| Workers | decoder `1ff3a06`, oracle `c8cba81` |
| Selection | `evidence/S02/osaka-transaction.jsonl`, SHA-256 `6cd8dfbc…`, fixtures `tests@v21.0.3` |
| Toolchain | Blood 0.0.21 `37743b7`, Python 3.12.3 |
| Trusted backend | `eth-keys` 0.7.0, `eth-hash` 0.7.1 (pycryptodome), `rlp` 5.0.0 |
| Scored decoder | `/tmp/tx`, SHA-256 `83f08c68…` |
| Results | `results.jsonl`, SHA-256 `16bdf8f3…` |

Blood ran offline with isolated stores (`BLOOD_TOOLCHAIN=local`, `BLOOD_OFFLINE=1`, `BLOOD_CALLS=off`, `BLOOD_NO_VERDICT_CACHE=1`, `BLOOD_CC=clang-18`). Synthetic data and public toy keys only.

## Trust boundary

The decoder gets `{"txbytes": "0x..."}` and nothing else. It has no fixture ID, expected value or hash. It parses RLP and checks ranges, including r and s against constants. After a successful decode, the Python adapter hashes, recovers the sender and computes intrinsic gas with the pinned libraries. There is no custom cryptography and no use of REVM. The adapter also splits the bytes with `rlp` and reports any field that differs as `disagree`, lists included. A missing common field, or `gasPrice` on types 0 and 1, fails the earlier interface check as `error`. Any other missing field is `disagree`.

## Results

| Outcome | Expected | Observed |
|---|---|---|
| Rejected with an accepted error name | 93 | 93, all by the decoder |
| Valid with the same hash, sender and intrinsic gas | 1 | 1 |
| Missing, unsupported, crash, timeout, disagree | 0 | 0 |

- 55 rows come from the EIP-7702 tests and 39 from the Frontier tests. 46 of the 93 rejections share one name, `TYPE_4_INVALID_AUTHORIZATION_FORMAT`.
- 15 rows accept more than one name. The other 78 rejections accept one.
- **Red.** S02 recorded 0 of 94, with no adapter. The harness fails the gate for omitted, generic, crashed, hung and unsupported answers. At integration a wrong `accessList`, `blobVersionedHashes` or `authorizationList` still scored as valid. So did leaving out any of 17 typed fields. The adapter now requires and compares every field of the type.
- **Independent controls.** Seven valid transactions cover types 0 to 4: the EIP-155 example and six signed by libsecp256k1. Five malformed controls get their own error. Every truncation of the seven, and four trailing bytes on each, is rejected.

| Check | Result |
|---|---|
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test`, VM and native | 35/35 each, 26 of them in `eth_tx` |
| `tests/test_tx.py` with the decoder | 17/17, no skips |
| `tests/test_frames.py` with both engines | 17/17 |
| BEVM against REVM, `adapters/frames.jsonl` | 8/8 frames agree, traces identical to S03 |
| `tools/ci/verify.sh` with the decoder and both frame engines | exit 0. 134 repository tests, 7 skipped (S05 benchmarks and DvP runner not supplied), and 10 kit tests |

The first parallel `blood` run was refused because the commands shared one store. It passed with a store each.

## Environment

- Ubuntu 24.04.4, Linux 7.0.0-44, x86-64, AMD EPYC, 8 CPUs. Clang 18.1.3 (`1:18.1.3-1ubuntu1`), libLLVM 20.1.2 (`1:20.1.2-0ubuntu1~24.04.3`), GNU ld 2.42 through Clang.
- Target `x86_64-unknown-linux-gnu`. Compile: `-O3 -march=x86-64-v3 -ffp-contract=off -Wno-override-module -ffunction-sections -fdata-sections -faddrsig -Werror=frame-larger-than -fPIC`.
- Link, with no explicit target: `-Wl,--gc-sections -Wl,--build-id=none -Wl,-z,relro,-z,now -Wl,--push-state -Wl,--as-needed -lm -ldl -lpthread -Wl,--pop-state -Wl,-z,pack-relative-relocs -Wl,-s`. The flags come from a logging `BLOOD_CC` wrapper around `clang-18`. That build, from an empty store, gave the scored decoder's hash.

## Replay

```bash
uv venv ~/sprint/txenv && uv pip install --python ~/sprint/txenv/bin/python -r adapters/tx/requirements.txt
blood check && blood lint && blood test --engine vm && blood test --engine native
blood build eth_tx.cli.main --release -o /tmp/tx
blood build bevm.cli.main --release -o "$BEVM_FRAME"
~/sprint/txenv/bin/python -B adapters/tx/oracle.py score --results /tmp/results.jsonl -- /tmp/tx
cmp /tmp/results.jsonl evidence/transactions/results.jsonl
TX_DECODE=/tmp/tx python3 -B -m unittest tests/test_tx.py
python3 -B adapters/compare.py "$BEVM_FRAME" "$REVM_FRAME" adapters/frames.jsonl
TX_DECODE=/tmp/tx bash tools/ci/verify.sh
```

`REVM_FRAME` is the prebuilt baseline, SHA-256 `6c51085c…`. `adapters/replay.sh` rebuilds it.

## Limits and gaps

- The frozen rows hold one valid transaction, no type 1 to 3 and no accepted type 4. Those rest on synthetic controls.
- A type 4 envelope that is cut short or has trailing bytes reports `TYPE_4_INVALID_AUTHORIZATION_FORMAT`, because the fixtures use that name. Other types report the RLP error. This rule follows the fixtures, not a specification.
- Some error names outside the selection were written from memory. `core/eth_tx/README.md` lists them. Check them before scoring more rows.
- Chain 1 is a constant. Type 3 network wrappers with blobs are `unsupported`. Not checked: gas limit against intrinsic gas, the EIP-7623 floor, the Osaka gas cap, fee order, init code size, blob count, and state rules such as balance and nonce. Authority signers are not recovered. Bad authority signatures within range decode, because execution skips the tuple.
- No independent transaction decoder was compared beyond the `rlp` split. The REVM comparison covers frames only. No fuzzing or timing was done. Without the Python libraries or `TX_DECODE`, the transaction tests skip in CI, which is not a pass.

## Spend

Wall time was 11.3 minutes of the 28 allowed, from 01:58:26 to 02:09:45 UTC on 24 December 2026, when this report was committed. Aggregate worker time is about 14 minutes, estimated from commit times and worker notes: decoder 5.5, oracle 4, integration 3, review fixes 1.5. Reviewer and host time is not included. Money and token cost are unknown.

**Approvals pending.** Host PR, CI and review, then the named gate owner. This report approves nothing. **Next.** Reuse `inspect()` and the decoded fields for signed synthetic transfers, and add intrinsic validity checks there.
