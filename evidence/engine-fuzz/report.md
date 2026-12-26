# Generated transactions through BEVM and REVM (#101)

26 December 2026 · issue #101 · base 9ab3340 · tested code aee0ae0 · seed `101`, cases 0 to 99,999

**Question.** Do BEVM and pinned REVM agree on whole Osaka transactions that no fixture contains?

**Answer.** On 121,495 generated transactions, **execution differs in one way only**: a creation at an address that has storage but no nonce and no code. There BEVM follows EIP-7610, and REVM and the pinned specification do not. The engines also give different reasons for refusing some transactions that have two faults. The specification sides with BEVM in 327 of those and with REVM in 58. This is a comparison on generated input, not proof of Osaka parity.

## Results

100,000 cases, and 21,495 of them again with a gas limit around or below what they used.

| Outcome | Transactions | Meaning |
|---|---:|---|
| `agrees` | 107,322 | Same status, gas, output, logs, allocation and state root. 49,821 succeed, 57,501 fail |
| `refused` | 10,760 | Same named reason |
| `unnamed` | 1,086 | Both refuse. REVM's decoder message has no name in the tables |
| `unsupported` | 1,867 | 1.5%, by reason below |
| `differs` | 460 | 60 creations, 399 refusals, 1 harness timeout |

| Unsupported | Transactions |
|---|---:|
| REVM: an integer wider than its decoder's type | 846 |
| Both: BLOCKHASH of an ancestor, which no input lists | 551 |
| REVM: sender code that starts like a delegation and has the wrong length | 463 |
| REVM: base fee wider than its type | 4 |
| BEVM: more than 1,024 precompile answers, the limit of the [bridge protocol](../../docs/precompiles.md). Case 79930 makes 2,938 calls | 2 |
| REVM: BLOCKHASH after a creation that collides in BEVM, case 92024 | 1 |

**Reached** by accepted transactions, measured in a REVM build with [coverage.patch](../../adapters/fuzz/coverage.patch): 150 of 150 Osaka opcodes, 18 of 18 precompiles, all 5 transaction types (15,235 to 30,671 accepted each), 7,497 creation transactions and call depth 491. The engines agreed on 19 named refusals. [summary.json](summary.json) has every count.

## Differences

The judge is EELS at `391d8a05`, run on every difference. [cases](cases) has small examples that `run.sh replay` accepts.

**1. Creation at an address with only storage: 60.** Creation transactions, CREATE and CREATE2 are all affected. Three cases by hand:

| Case | BEVM | REVM and EELS |
|---|---|---|
| [Creation transaction](cases/storage-only-creation-tx.json), empty init code, gas limit 200,000 | fails, 200,000 gas | succeeds, 53,000 gas, storage cleared |
| [CREATE](cases/storage-only-create.json) | pushes 0, 197,717 gas | creates, 53,019 gas |
| [CREATE2](cases/storage-only-create2.json) | pushes 0, 197,717 gas | creates, 53,021 gas |

EELS `account_deployable` reads the nonce and the code hash only, and `process_create_message` then clears the storage. EIP-7610 asks for a collision, for all forks. BEVM's [create.blood](../../core/bevm/create.blood) follows the EIP on purpose. By the pinned specification BEVM is wrong, and by the EIP the other two are. No published Osaka fixture shows it: neither engine fails one for this reason. No such account can come from Osaka execution, because every contract starts with nonce 1. They date from before EIP-161.

**2. Two faults, two names: 399.** Both engines refuse, and no state changes. EELS checks intrinsic gas and floor, init code size, gas cap, nonce maximum and priority fee first. Then come block gas, blob gas, chain ID, signature, fees, blobs, the authorization list, nonce, funds and sender code.

| EELS agrees with | Transactions | Cause |
|---|---:|---|
| BEVM | 327 | REVM's own order. It checks fees and the block gas limit before intrinsic gas, and sender code before nonce and funds. Its adapter recovers the signature before all of them |
| REVM | 58 | BEVM's decoder refuses a [maximal nonce](cases/nonce-max-or-gas-cap.json) (37), an [empty authorization list](cases/empty-list-or-base-fee.json) (14), [no blobs](cases/zero-blobs-or-gas-cap.json) (5) or a [wrong blob version](cases/blob-version-or-priority-fee.json) (2) before any gas or fee rule |
| Neither | 14 | 13 have a malformed signature or authorization, which EELS refuses while decoding without a name. In one, EELS names a third fault |

**3. A timeout: 1.** Case 26908 calls the KZG precompile 243 times. The bridge runs the transaction again for each new answer and passed its 200 seconds. Alone with a longer limit it took 244 runs, and every field equals REVM's.

**Where both may be wrong.** EELS also ran every 20th case, 6,098 transactions: 5,392 agree with BEVM, 561 refuse alike, 81 are unnamed, 26 unsupported and 38 differ. Six of the 38 are the creations above. The other 32 are refusals. BEVM's decoder or its adapter names an integer of too many bits (15), a nonce, a list, a chain ID or a signature before the rule that EELS reaches first.

## Planted faults

[faults.sh](../../adapters/fuzz/faults.sh) changes one line in a copy of the engine. All 12 were found, with seed `faults` and cases counted from 0. The two known differences were not counted.

| Fault | First case | Shows in | Smallest case, bytes of code and data |
|---|---:|---|---:|
| Existing authority gets no refund | 0 | gas | 0 |
| Call keeps no 64th | 1 | status, gas | 57 |
| STATICCALL's rule not inherited | 14 | gas | 90 |
| Refund for clearing a slot is 15,000 | 16 | gas | 528 |
| Memory price without its square | 16 | gas | 520 |
| Log survives a revert | 17 | logs | 37 |
| Delegated target costs nothing | 36 | gas | 236 |
| Warm slot survives a revert | 73 | gas | 77 |
| Warm account survives a revert | 73 | gas | 44 |
| SELFDESTRUCT removes any account | 73 | state | 3 |
| Creation keeps no 64th | 126 | status, gas, logs | 440 |
| Transient storage survives a revert | 1,835 | output | 837 |

## Failures on the way

- Two earlier generators ran against the same faults. Both runs were stopped at the transient storage fault, still not found after several minutes. Programs now call one contract twice and read a slot before they change it. The faults guided that change, so the table flatters the generator for these twelve.
- The first fault run tested the unchanged engine, because the compiler followed the checkout's store. The script now uses a store of its own and refuses an engine equal to the original.
- The label for difference 1 first covered every difference in a case with such an account. It now needs the difference to go away without the storage.
- Cutting down the cases of cases 20,000 to 39,999 was stopped by hand, after the counts were written.

## Checks

| Check | Result |
|---|---|
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test`, and with `--engine vm` | 433/433 each |
| `bash tools/ci/verify.sh` with the transaction programs set | 331 run, 0 failed, 35 skipped for programs that were not built, kit 10/10 |
| `tests/test_fuzz.py`, part of those | 14/14, 2 of them with the real engines. Five one-line faults in the tool each failed their test |

## Limits

- Both engines use `revm-precompile`, so agreement on a precompile's result proves little.
- Python recovers BEVM's senders and authorities. The in-process and standalone engines were not run.
- One transaction to a block, no system calls, no block hashes. Depth 1,024 is out of reach under the 16,777,216 gas cap.
- The 1,867 unsupported transactions have no comparison at all.
- 121,495 transactions are few for faults that need three or more conditions. One planted fault took 1,836 cases.

## Next decision

- **For the owners:** keep EIP-7610 or follow the pinned specification at storage-only addresses. Osaka's fixtures do not decide it.
- Move BEVM's four decoder checks behind the gas rules, or document the order as it is.

## Replay

With `$S` from [evm-replay.md](../../docs/evm-replay.md) and `EELS` as in the [guide](../../adapters/fuzz/README.md):

```bash
. "$S/env"
for start in 0 20000 40000 60000 80000; do
  COVERAGE=1 EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-$start --seed 101 --start $start --cases 20000 --judge-every 20 --shrink 8
done
bash adapters/fuzz/faults.sh BUILD FAULTS
EELS=DIR bash adapters/fuzz/run.sh BUILD replay evidence/engine-fuzz/cases/*.json
```

Ubuntu 24.04, Linux 6.18.44, x86-64. Blood 0.0.22 (`22a8a91f`), Clang 18.1.3, Python 3.12.3, REVM v120 `6b2e655b`. SHA-256: `bevm-tx` e71d30e32373c1ac4d37d8f61f715ec9b3187f4d48a568090dd621e398fcd899, `state-reference` 4d0da89e77dc353896ddf9649e8d2685dd0b9acc3846d3d90ddde9b576329bf1. Each run of 20,000 cases exits 1, because it finds the differences above.
