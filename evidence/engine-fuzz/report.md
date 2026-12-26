# Generated transactions through BEVM and REVM (#101, #109)

26 December 2026 · issue #101 · base 9ab3340 · tested code aee0ae0 · seed `101`, cases 0 to 99,999

**Question.** Do BEVM and pinned REVM agree on whole Osaka transactions that no fixture contains?

**Answer.** On 121,495 generated transactions, **execution differs in one way only**: a creation at an address that has storage but no nonce and no code. There BEVM follows EIP-7610, and REVM and the pinned specification do not. The engines also give different reasons for refusing some transactions that have two faults. The specification sides with BEVM in 327 of those and with REVM in 58. This is a comparison on generated input, not proof of Osaka parity. [Amsterdam](#amsterdam) has 55,115 transactions of its own, with one more way: REVM accepts a gas limit that Amsterdam forbids. The [older forks](#the-forks-before-osaka) have 15,662, with one more on Spurious Dragon.

The counts of Osaka and Amsterdam are from before issue 109. Since its fix, [BEVM names the fault that the specification reaches first](#two-faults-after-issue-109), unless an integer is too wide for its type.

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

## Amsterdam

Tested code f41553d · seed `109`, cases 0 to 45,499, and 9,615 of them again with a gas limit around or below what they used

**Answer.** Where BEVM and REVM both execute a transaction, they differ in one way only, as on Osaka: a creation at an address with only storage. REVM also executes transactions with a gas limit that Amsterdam forbids.

| Outcome | Transactions | Meaning |
|---|---:|---|
| `agrees` | 48,762 | Same status, gas, output, logs, allocation and state root |
| `refused` | 4,426 | Same named reason |
| `unnamed` | 442 | Both refuse. REVM's decoder message has no name in the tables |
| `unsupported` | 805 | 372 have an integer wider than REVM's type, 243 ask for the hash of a block, 188 have sender code that REVM's adapter can't read, 2 have a base fee wider than its type |
| `differs` | 680 | 128 gas limits, 30 creations, 522 refusals |

**Reached** by accepted transactions: 154 of 154 opcodes, 18 of 18 precompiles, all 5 transaction types (6,894 to 14,066 accepted each), 3,453 creation transactions and call depth 494. [summary-amsterdam.json](summary-amsterdam.json) has every count. A separate build that counts state gas events ran 1,200 cases with another seed, 1,024 of them accepted:

| State gas event | Times |
|---|---:|
| A charge from the reserve only, partly spilled, wholly spilled | 179, 98, 424 |
| A charge that runs out of gas | 154 |
| A refill to ordinary gas, to the reserve, to both | 151, 99, 31 |
| A callee's refill that repays its caller | 6 |
| A code deposit that runs out of gas | 17 |

### Differences on Amsterdam

EELS ran on all 680.

**1. A gas limit above 2^32 - 1: 128.** BEVM refuses it and REVM runs it. EIP-8037 asks for `tx.gas <= TX_MAX_TOTAL_GAS_LIMIT`, which is 4,294,967,295, and `validate_transaction` of the specification checks it. **BEVM is right by both.** In the [small case](cases/amsterdam-gas-over-32-bits.json) the limit is 4,294,967,296 and REVM uses 15,000 gas. With one gas less, all three accept.

**2. Creation at an address with only storage: 30.** The same difference as on Osaka. **By the specification REVM is right, by EIP-7610 BEVM is.**

| Case, gas limit 500,000 | BEVM | REVM and EELS |
|---|---|---|
| [Creation transaction](cases/amsterdam-storage-only-creation-tx.json) | fails, 500,000 gas | succeeds, 207,600 gas |
| [CREATE](cases/amsterdam-storage-only-create.json) | pushes 0, 311,892 gas | creates, 210,619 gas |
| [CREATE2](cases/amsterdam-storage-only-create2.json) | pushes 0, 311,892 gas | creates, 210,621 gas |

**3. Two names for a refusal: 522.** Both engines refuse, and no state changes.

| EELS agrees with | Transactions | Cause |
|---|---:|---|
| BEVM | 385 | REVM's own order, such as the block gas limit before the [limit of 2^32 - 1](cases/amsterdam-gas-over-32-bits-or-block-gas.json) |
| BEVM | 102 | Only one fault: a calldata floor above 2^24. The specification raises one error for all intrinsic gas faults, so the name comes from the official fixtures, which say `INTRINSIC_GAS_TOO_LOW`. REVM's message says floor |
| REVM | 28 | BEVM's decoder refuses a maximal nonce (23), an empty authorization list (3), no blobs (1) or a wrong blob version (1) before the rule that EELS reaches first. Issue 109 covers these |
| Neither | 7 | A malformed authorization or signature in bytes that EELS can't decode either. It gives no name |

EELS also ran every 20th case, 2,734 transactions: 2,411 agree with BEVM, 274 refuse alike, 23 are unnamed, 14 unsupported and 12 differ. All 12 are refusals. In 10 the decoder names an integer of too many bits first, and 2 belong to issue 109.

### Planted Amsterdam faults

`faults.sh BUILD FAULTS 10000 faults Amsterdam` found all 12. The known differences were not counted. Each fault ends its run at the first case that differs.

| Fault | First case | Shows in | Smallest case, bytes of code and data |
|---|---:|---|---:|
| Code costs nothing to hash | 6 | gas | 4 |
| A transfer to the sender itself logs | 25 | logs | 0 |
| A failed frame keeps its state gas charge | 32 | gas, crash | 68 |
| A revert burns the spilled gas | 55 | gas | 40 |
| Every delegation pays for its authority's first write again | 57 | gas, logs | 0 |
| A callee's refill doesn't repay its caller | 69 | status, gas, output, logs | 294 |
| EXCHANGE reaches one item too deep | 75 | gas, output | 440 |
| A refill skips ordinary gas | 97 | logs | 139 |
| A failed call still pays for the new account | 162 | status, gas, output, logs | 376 |
| Delegations survive an early failure, which must undo them | 177 | state | 0 |
| Osaka's limit on code size | 2,619 | gas | 1,164 |
| SELFDESTRUCT to itself burns the balance | 4,914 | state | 208 |

## The forks before Osaka

Tested code c38cdb3 · seed `110`, 1,000 cases for each fork, and 2,662 of all 13,000 again with a gas limit around or below what they used · `bevm-tx`

**Answer.** No difference in an accepted transaction is against BEVM, except where it keeps EIP-7610 on purpose ([ADR 0014](../../docs/adr/0014-forks-before-osaka.md)). EELS ran **every** transaction, not only the differences.

| Fork | Transactions | `agrees` | `refused` | `unnamed` | `unsupported` | Storage-only creation | Account 3 | Two names |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Frontier | 1,192 | 1,015 | 146 | 8 | 17 | 0 | 0 | 6 |
| Homestead | 1,180 | 976 | 158 | 11 | 23 | 2 | 0 | 10 |
| TangerineWhistle | 1,201 | 1,024 | 138 | 12 | 19 | 0 | 0 | 8 |
| SpuriousDragon | 1,203 | 1,063 | 106 | 6 | 23 | 0 | 2 | 3 |
| Byzantium | 1,206 | 1,069 | 99 | 10 | 24 | 2 | 0 | 2 |
| ConstantinopleFix | 1,199 | 1,080 | 89 | 6 | 24 | 0 | 0 | 0 |
| Istanbul | 1,221 | 1,096 | 97 | 7 | 16 | 1 | 0 | 4 |
| Berlin | 1,209 | 1,072 | 107 | 7 | 20 | 1 | 0 | 2 |
| London | 1,195 | 1,038 | 112 | 12 | 27 | 0 | 0 | 6 |
| Paris | 1,225 | 1,087 | 108 | 4 | 21 | 0 | 0 | 5 |
| Shanghai | 1,222 | 1,082 | 109 | 5 | 18 | 1 | 0 | 7 |
| Cancun | 1,194 | 1,034 | 119 | 8 | 22 | 3 | 0 | 8 |
| Prague | 1,215 | 1,066 | 106 | 9 | 27 | 3 | 0 | 4 |
| **All** | **15,662** | **13,702** | **1,494** | **105** | **281** | **13** | **2** | **65** |

The last three columns are the 80 differences from REVM. EELS sides with REVM in the 13 creations and with BEVM in the other 67. Beyond those 13, EELS and BEVM differ in 52 names, all for an integer wider than its type.

**Account 3** ([small case](cases/empty-account-3.json)). A transaction calls the empty account 3 and then fails. From Spurious Dragon an empty account is deleted once a transaction touches it. REVM deletes this one, and BEVM and EELS keep it, because `process_message_call` forgets every touched account when the transaction fails. The specification's exception for account 3 covers only a failed inner call. The generator also met this once on Berlin. No published test shows it.

## Two faults, after issue 109

Tested code b5deb6f · seed `109`, two faults in every transaction, EELS on every one

**Answer.** BEVM names the fault that EELS reaches first on all 15 forks. The only other names are for integers wider than their type: a gas limit or nonce over 64 bits, or a gas price over 256. The decoder can't hold them, so it always names them first.

| Fork | Transactions | Same name | EELS gives no name | Accepted by both | Integer too wide | Any other name |
|---|---:|---:|---:|---:|---:|---:|
| Osaka | 10,004 | 7,921 | 1,666 | 19 | 398 | **0** |
| Amsterdam | 10,028 | 8,018 | 1,600 | 54 | 356 | **0** |
| The 13 before Osaka, 1,000 cases each | 13,012 | 10,335 | 1,864 | 87 | 726 | **0** |

On Osaka and Amsterdam `bevm-tx` and `bevm-signed` gave the same results. The older forks ran through `bevm-signed`. EELS gives no name when the bytes can't be decoded.

**Control.** The programs from before the fix (f389512) gave another name than EELS, wide integers aside, in 108 of the first 1,000 Osaka cases, 29 on Amsterdam and 111 on Berlin. The [26 chosen transactions](../../tests/rejection_vectors.json) on 15 forks make 390 expected names. The old programs miss 98 and the new ones none. `bevm-tx` itself has the same bytes before and after, because only the decoder and what calls it changed.

**The frozen corpora**, through both programs:

| Corpus | Pass | SHA-256 of the rows, the same for both programs |
|---|---:|---|
| Osaka | 14,664 of 14,664 | `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64` |
| Amsterdam | 16,907 of 16,907 | `38b5732792f372a356eed3b69c0183bfa426eac88b2c0c1ff64250dea80dd17d` |
| The 13 before Osaka | 51,976 of 51,988 | Those in the [older forks' report](../older-forks-parity/report.md) |

The other 12 are the `unsupported` ones of that report. The decoder also passes all 94 transaction tests with the same rows as before.

## Failures on the way

- Two earlier generators ran against the same faults. Both runs were stopped at the transient storage fault, still not found after several minutes. Programs now call one contract twice and read a slot before they change it. The faults guided that change, so the table flatters the generator for these twelve.
- The first fault run tested the unchanged engine, because the compiler followed the checkout's store. The script now uses a store of its own and refuses an engine equal to the original.
- The label for difference 1 first covered every difference in a case with such an account. It now needs the difference to go away without the storage.
- Cutting down the cases of cases 20,000 to 39,999 was stopped by hand, after the counts were written.
- The first Amsterdam run crashed on a negative gas limit that the generator had made. It was fixed and started again from case 0.
- The coverage patch and the fault for creation gas had stopped fitting the engine. Both are repaired, and tests now check that every fault changes one line.
- Three planted faults stopped fitting again when the older forks came. All 12 Osaka faults were then found once more, at the same first cases.
- The first trial on the older forks showed three mistakes of the tool: sender code that no older fork can have, the output of a failed frame that EELS leaves in its trace, and no name for the account 3 difference.
- Prague's corpus through `bevm-tx` twice passed every case but exited 1, because one batch passed 130 seconds on a busy machine. With the limits of 250 and 260 seconds from the older forks' report it exits 0.

## Checks

| Check | Result |
|---|---|
| `blood check`, `blood lint` | clean, 0 findings |
| `blood test`, and with `--engine vm` | 433/433 each |
| `bash tools/ci/verify.sh` with the transaction programs set | 331 run, 0 failed, 35 skipped for programs that were not built, kit 10/10 |
| `tests/test_fuzz.py`, part of those | 14/14, 2 of them with the real engines. Five one-line faults in the tool each failed their test |

## Limits

- Both engines use `revm-precompile`, so agreement on a precompile's result proves little.
- Python recovers BEVM's senders and authorities, except in the two-fault runs of `bevm-signed`.
- 1,000 cases for each older fork are few, and no fault was planted there.
- One transaction to a block, no system calls, no block hashes. Depth 1,024 is out of reach under the 16,777,216 gas cap.
- The 1,867 unsupported transactions have no comparison at all.
- 121,495 transactions are few for faults that need three or more conditions. One planted fault took 1,836 cases.

## Next decision

- **For the owners:** keep EIP-7610 or follow the pinned specification at storage-only addresses. Osaka's fixtures do not decide it.
- **For the owners:** whether an integer too wide for its type should still get its own name when another fault comes first.

## Replay

With `$S` from [evm-replay.md](../../docs/evm-replay.md) and `EELS` as in the [guide](../../adapters/fuzz/README.md):

```bash
. "$S/env"
for start in 0 20000 40000 60000 80000; do
  COVERAGE=1 EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-$start --seed 101 --start $start --cases 20000 --judge-every 20 --shrink 8
done
bash adapters/fuzz/faults.sh BUILD FAULTS
for start in $(seq 0 3500 42000); do
  COVERAGE=1 EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-A-$start --fork Amsterdam --seed 109 --start $start --cases 3500 --judge-every 20 --shrink 8
done
bash adapters/fuzz/faults.sh BUILD FAULTS-A 10000 faults Amsterdam
for fork in Frontier Homestead TangerineWhistle SpuriousDragon Byzantium ConstantinopleFix Istanbul Berlin London Paris Shanghai Cancun Prague; do
  EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-$fork --fork $fork --seed 110 --cases 1000 --judge-every 1 --shrink 0 --batch 125
  EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-2-$fork --fork $fork --seed 109 --cases 1000 --faults 2 --judge-every 1 --shrink 0 --batch 125
done
for fork in Osaka Amsterdam; do
  EELS=DIR bash adapters/fuzz/run.sh BUILD run OUT-2-$fork --fork $fork --seed 109 --cases 10000 --faults 2 --judge-every 1 --shrink 0 --batch 125
done
EELS=DIR bash adapters/fuzz/run.sh BUILD replay evidence/engine-fuzz/cases/*.json
```

Ubuntu 24.04, Linux 6.18.44, x86-64. Blood 0.0.22 (`22a8a91f`), Clang 18.1.3, Python 3.12.3, REVM v120 `6b2e655b`. SHA-256: `bevm-tx` e71d30e32373c1ac4d37d8f61f715ec9b3187f4d48a568090dd621e398fcd899, `state-reference` 4d0da89e77dc353896ddf9649e8d2685dd0b9acc3846d3d90ddde9b576329bf1. The Amsterdam runs used `bevm-tx` 168a4a7f79e22b17c44722289a9a17ba806273ca104fba27bc994f30ed37197f. The older forks and the two-fault runs used `bevm-tx` d7006d8e1e4fcf22a7c5f3d752439329c6136b058517090946c6fc78a44655fc, the decoder `tx` 07d6fe3dd857768f1879071bf5933472da8d29f7d0bddf033f1834ddcc8aa360 and `bevm-signed` 3bfcae485d673b6b8ae5c9b481ec93173f703596e416a880798ce015fa20c3e8, which took the place of the `--bevm` command that `run.sh` writes. Each run exits 1, because it finds the differences above.
