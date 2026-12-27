# Loading an account without its code (#140)

**Question.** Is it worth it that BEVM asks a `StateSource` for code apart from the account, by its hash?

**Answer.** No, by the [rule](RULE.md) that was fixed before the count. Of the codes that the official Osaka blocks load, 1.3% are never needed, and they are 0.09% of the bytes from the source. The two synthetic blocks have none. **We recommend closing #140** and leaving [ADR 0013](../../docs/adr/0013-state-on-demand.md) as it is. So there is no design here.

## Why there is so little

The issue names a transfer to a contract as an example, but that runs the contract, so it needs the code. A call that sends nothing does too. What is left is `BALANCE`, `EXTCODEHASH`, a creation at a contract's address, a delegate whose call fails, and ether that arrives without a call: withdrawals, fees and `SELFDESTRUCT`.

## Results

Every valid block ran on a state that starts empty. *Unneeded* code is never run, copied, measured or checked for a delegation. The state root doesn't need it, because the account's code hash is enough there. *Repeated* code is needed, but equal to code that the source has already given.

| | `mixed` | `spread` | Osaka tests | Amsterdam tests |
|---|---:|---:|---:|---:|
| Tests | 1 | 1 | 16,151 | 24,175 |
| Valid blocks | 1 | 1 | 18,212 | 27,066 |
| Accounts loaded | 42 | 535 | 146,313 | 259,392 |
| Contracts among them | 7 | 196 | 96,142 | 186,555 |
| Contracts with unneeded code | 0 | 0 | 1,263 | 1,325 |
| Different codes, added up over the tests | 6 | 6 | 94,679 | 183,748 |
| Bytes from the source | 12,495 | 364,994 | 40,798,926 | 98,218,461 |
| Bytes of code | 5,759 | 299,402 | 22,370,214 | 61,880,541 |
| Bytes of unneeded code | 0 | 0 | 37,547 | 37,768 |
| Bytes of repeated code | 1,244 | 294,887 | 102,228 | 109,685 |

| Workload | Accounts | Contracts | Unneeded | Bytes of code | Repeated bytes |
|---|---:|---:|---:|---:|---:|
| `eth` | 3 | 0 | 0 | 0 | 0 |
| `transfer` | 3 | 1 | 0 | 1,244 | 0 |
| `swap` | 5 | 3 | 0 | 4,661 | 1,244 |
| `block` | 36 | 3 | 0 | 4,661 | 1,244 |

**Against the rule.** A group has to pass 1 and also 2 or 3. None does.

| | Needed | `mixed` | `spread` | Osaka tests | Amsterdam tests |
|---|---:|---:|---:|---:|---:|
| 1. Unneeded and repeated bytes, of all bytes | 10% | 9.96% | **80.8%** | 0.34% | 0.15% |
| The same, mean over test functions | 10% | | | 0.21% | 0.11% |
| 2. Reads of a database saved | 5% | 0 | 0 | 0.26% | 0.13% |
| The same, mean over test functions | 5% | | | 0.92% | 0.48% |
| 3. Instructions saved, of the whole block | 1% | under 0.01% | 0.11% | | |

**`mixed` misses 1 by a convention.** An account that isn't there counts as 72 bytes, like any other. Without the only one, `mixed` has 10.01% and passes 1. It still saves no read and under 0.01% of the instructions, so it fails 2 and 3.

**`spread` passes 1 only by sharing.** Its 192 pools and tokens have two different codes. A source can already keep a code by its hash and read it from the database once, without a change to BEVM. What it can't avoid is the copies: one that it returns, and one that the record of the block keeps.

**What a copy costs.** The source made 100 more copies of each code. That added 8,441,137 instructions to the 154,115,460 of `spread`, so one copy of all 196 codes takes 84,411, or about 430 for each code. The change would avoid two copies of each repeated code. It would take 18 to save 1%. On `mixed`, one copy of all seven codes takes 2,552 of 144,958,675 instructions.

**Where unneeded code comes from.** 1,157 of the 1,263 on Osaka were read by no opcode that looks at accounts: withdrawals, `SELFDESTRUCT`, creations and fees. One test alone, `test_many_withdrawals`, has 400. Only 106 come from `BALANCE` or `EXTCODEHASH`. On Amsterdam it is 1,199 and 126.

**Codes that a design with a size and a first few bytes would also save** are as rare. On Osaka 145 were only measured and 227 only checked for a delegation, 111,592 bytes together. On Amsterdam it is 157 and 650, with 285,087 bytes.

**System contracts** are two thirds of the contracts in the Osaka tests, because every block calls four of them. Without them, unneeded code is 4.0% of the contracts, and unneeded and repeated bytes are 0.6% of what is left. This figure isn't part of the rule. It shows that they don't hide a different answer.

## Checks

| Check | Expected | Observed |
|---|---|---|
| Valid blocks of both corpora | 45,278, from the [corpus report](../block-corpus/report.md) | 45,278 |
| Each block on demand agrees with its header, and so does the root of its final state | All | All |
| The source is asked once for each account | All tests | All tests |
| The same with other bytes in place of 2,555 unneeded codes | All | All |

The other 33 unneeded codes were read by `EXTCODEHASH`, which has to see the right ones.

**The last check can fail.** One kind of use at a time was left out of the count on purpose, in a copy of `count.blood`. The other bytes then broke some tests each time:

| Left out | Osaka tests that failed | Amsterdam tests that failed |
|---|---:|---:|
| `EXTCODEHASH` | 7 | 7 |
| `EXTCODECOPY` | 118 | 749 |
| `EXTCODESIZE` | 6 | 7 |
| Delegations | 173 | 577 |
| Delegations and running | All | Not reached |

## Bias

None of this is mainnet, and the two kinds of input are off in opposite directions.

- **The tests favour the change in how often.** They look for edge cases, so they use `BALANCE`, `EXTCODEHASH` and `SELFDESTRUCT` on contracts, and withdrawals to them, far more than users do. Even so they are far under the rule.
- **The tests work against it in bytes.** An unneeded code there has 30 bytes on average, and a contract on mainnet has thousands. So condition 2, which counts codes and not bytes, says more.
- **The synthetic blocks work against it.** They have no opcode or withdrawal that leaves a code unneeded, by their design. Real blocks have some: withdrawals and fees to contracts, and contracts that read the balance of others. This count can't say how many.
- **Sharing is too high in `spread`,** where all pools have one code, and too low in the tests, where each contract is made for its case. Mainnet has many equal proxies.

## Inputs and commands

- **Engine** `df203df`, with the notes that [mark.py](mark.py) adds to a copy. They take about 0.3% of the instructions above. **Blood** 0.0.24, and callgrind for the instructions. No time was measured.
- **Tests:** the frozen corpus of #118, all valid blocks of its `Osaka` and `Amsterdam` networks. The 1,312 Osaka and 2,242 Amsterdam tests without a valid block are left out, and so is every invalid block. The blocks of a test run on one `State`.
- **Synthetic blocks:** those of [experiments/blocks](../../experiments/blocks/README.md), checked against its `SHA256SUMS`, and the fixtures of [experiments/workloads](../../experiments/workloads/fixtures/README.md).
- [figures.json](figures.json) has every count of accounts, slots and codes. `replay.sh` writes the instructions to `work.txt`.
- **To repeat the check that can fail,** remove one use from `needs` in [count.blood](count.blood), or `| bevm.HASHED` where it fills `lies`.
- **Machine:** 4 virtual CPUs of an Intel Xeon, Linux 6.18.44 x86-64, glibc 2.39, Clang 18.1.3, valgrind 3.22.0. What a copy costs depends on the `memcpy` that glibc picks for the processor.

```sh
bash evidence/account-code/replay.sh CORPUS CASES NEW_DIR
```

## Limits

- Memory wasn't measured, nor a source with a real database. Condition 2 counts its reads and not how long they take.
- Instructions don't show cache misses. A copy of 24 KB costs more than their number says.
- Condition 3 counts the two copies on loading, and nothing else that the change could avoid. A new balance copies the code into the journal once more, and `EXTCODEHASH` hashes all of it. The issue also names hashing for the state root, where little is left: `run_block_on_tree` hashes only new code, and `state_root` remembers the hashes of eight codes, more than the six in each synthetic block.
- Condition 3 ran on Osaka blocks only. On Amsterdam each transaction has a record of its own, which copies the code of each contract once more. At 430 instructions for a code of this size, 1% of `spread` would take some 3,600 copies, or 14 for each transaction.
- `BALANCE` of one contract still loads all of its code. A caller whose transactions do mostly that would gain from the change, and none of these inputs is like that.

## Next decision

Close #140, or keep it open for a trace of real blocks. This repository has synthetic data only, so such a trace has to come from somebody who runs BEVM on real state. At least one read in 20 should then be a code that nothing needs, as in condition 2.
