# What a new fork changes for a transaction

`bevm diff` runs one transaction under two forks and shows what differs: whether it succeeds, its gas, output, logs, balances, nonces, code and storage. You need no Blood to use it. It never uses the network, so the state comes from your file. Use synthetic data.

## Build

There is no download yet. You need x86-64 Linux with an x86-64-v3 CPU and glibc 2.38 or later, such as Ubuntu 24.04, and the packages `clang-18`, `lld-18`, `git`, `curl` and `tar`. From the root of a clone of this repository:

```bash
bash standalone/diff/build.sh ./bevm
```

The script downloads the pinned Blood compiler, checks its SHA-256 and installs nothing on your system. It links the prebuilt [archive of `bevm_native`](../standalone/bevm_native/README.md#the-archive), as every program does that uses that package.

## Run the example

[transfer.json](../standalone/diff/transfer.json) sends 1 wei to an account that doesn't exist, with a gas limit of 500,000.

```bash
./bevm diff standalone/diff/transfer.json --from osaka --to amsterdam
```

```text
osaka: succeeds, gas used 21000
amsterdam: succeeds, gas used 204600, state gas 183600

What differs, osaka -> amsterdam:
  gasUsed: 21000 -> 204600
  stateGas: 0 -> 183600
  logs: 0 -> 1
  log 0: none -> from 0xfffffffffffffffffffffffffffffffffffffffe topics [0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef, 0x0000000000000000000000007e5f4552091a69125d5dfcb7b8c2659029395bdf, 0x00000000000000000000000000000000000000000000000000000000000000dd] data 0x0000000000000000000000000000000000000000000000000000000000000001
  balance 0x7e5f4552091a69125d5dfcb7b8c2659029395bdf: 999999999999810999 -> 999999999998158599
  balance 0x2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a: 42001 -> 409201

Chosen by this program:
  currentRandom = 0 on both forks
  currentExcessBlobGas = 0 on both forks
  slotNumber = 0 on amsterdam
```

A fork that refuses a transaction gives the rule in the first lines, such as `refused, NONCE_MISMATCH_TOO_LOW`, and the state stays as it was. Balances are in wei. Output, code or log data of more than 256 bytes is cut to its first 32 bytes, with its size and the Keccak-256 hash of the whole. For code that is the code hash. `--json` never cuts. Now change `gasLimit` to `0x5208`, which is 21,000. Osaka still succeeds and Amsterdam fails.

### Where these numbers come from

| | Osaka | Amsterdam |
|---|---:|---:|
| The sender | 21,000 for the whole transfer | 12,000 ([EIP-2780](https://eips.ethereum.org/EIPS/eip-2780)) |
| Reaching the target | | 3,000 (EIP-2780) |
| Moving value, with a log ([EIP-7708](https://eips.ethereum.org/EIPS/eip-7708)) | | 6,000 (EIP-2780) |
| State gas for a new account | | 120 bytes × 1,530 = 183,600 ([EIP-8037](https://eips.ethereum.org/EIPS/eip-8037)) |
| **Gas used** | **21,000** | **204,600** |

Before it runs a transaction, Amsterdam asks only for the first three, which are 21,000. So a limit of 21,000 is valid, but the new account can't be paid for. The transaction fails and loses all its gas.

The sender pays the base fee of 7 and a tip of 2 for each gas. That leaves 10^18 - 1 - 9 × 21,000 wei on Osaka and 10^18 - 1 - 9 × 204,600 on Amsterdam. The beneficiary had 1 wei and gets the tips.

## Your own transaction

The file is one JSON object with `env`, `pre` and `tx`. Numbers and bytes are strings of `0x` and hex digits.

| Field | Content |
|---|---|
| `env` | The block. `currentCoinbase`, `currentGasLimit`, `currentNumber` and `currentTimestamp` are required. `currentDifficulty`, `currentBaseFee`, `currentRandom`, `currentExcessBlobGas` and `slotNumber` are optional |
| `pre` | Every account that the transaction can reach, by address, each with `nonce`, `balance`, `code` and `storage`. An account that isn't there doesn't exist, and a slot that isn't there is zero |
| `tx` | The transaction without a signature: `type` as a number, then `sender`, `nonce`, `gasLimit`, `to`, `value`, `data`, `maxFeePerGas`, `maxPriorityFeePerGas` and `accessList`. `to` is `0x` to create a contract |

- Types 0 and 1 have one gas price. Put it in both fee fields.
- Type 3 also has `maxFeePerBlobGas` and `blobVersionedHashes`.
- Type 4 also has `authorizationList`. Each entry has `chainId`, `address`, `nonce` and `authority`, which is the account that signed it, or `0x` if nobody did.

These are the fields of [`bevm-tx`](../core/bevm/tx_wire.blood). The chain ID is 1.

**What the program chooses.** Each fork needs its own block fields. One that a fork needs and your file leaves out is zero, and the output names it. One that a fork doesn't have is ignored on that fork, such as `slotNumber` on Osaka, or a difficulty since Paris.

**Blob gas.** Each fork has its own fraction to turn `currentExcessBlobGas` into a price: 3338477 on Cancun, 5007716 on Prague and Osaka, and 11684671 on Amsterdam. Mainnet has had Amsterdam's [since January 2026](standalone.md#run), while still on Osaka. To compare with mainnet's Osaka, add `--blob-fraction 11684671`, which sets it for both forks.

## Options

| Option | Meaning |
|---|---|
| `--from FORK`, `--to FORK` | Required. `frontier`, `homestead`, `tangerinewhistle`, `spuriousdragon`, `byzantium`, `petersburg`, `istanbul`, `berlin`, `london`, `paris`, `shanghai`, `cancun`, `prague`, `osaka` or `amsterdam` |
| `--json` | One JSON object instead of text |
| `--blob-fraction N` | The fraction for both forks, from 1 to 2^32 - 1 |
| `--skip CHECK` | Leave out one check of the transaction: `nonce`, `balance`, `base-fee`, `block-gas-limit` or `sender-code`. Repeat it for another check. Anything else given twice is refused |

All checks are on unless you skip them. With one off, the result is a simulation and not an Ethereum result, and the output says so. [ADR 0012](adr/0012-simulation-switches.md) says what each one means. Without the balance check, a sender who can't pay gets the missing ETH, and the output shows the amount as `weiGivenToSender`.

| Exit status | Meaning |
|---|---|
| 0 | Nothing differs |
| 1 | Something differs |
| 2 | The arguments or the file are wrong. The message says what, and there is no result |
| 3 | At least one fork is `unsupported`: this program can't tell, so it shows no difference. See [ADR 0004](adr/0004-unsupported-is-not-a-result.md) |
| 4 | The program itself failed. Never an Ethereum result |

## JSON output

| Field | Content |
|---|---|
| `result` | `same`, `different`, `unsupported` or `error` |
| `from`, `to` | The whole result on each fork, in the shape of a [`bevm-signed` reply](standalone.md#run). `id` is the fork |
| `chosen` | What the program chose, each with `fork`, `field` and `value` |
| `skipped` | The checks that you skipped |
| `differences` | Each with `field`, `address`, `slot`, `from` and `to`. `address` and `slot` are empty where they don't apply. Not there if `result` is `unsupported` or `error` |

## Test

```bash
S=PREPARED bash standalone/diff/test.sh NEW_DIR
```

`PREPARED` is the [prepared environment](evm-replay.md). The test builds the program and `bevm-signed`, and compares them on 400 cases of the Osaka corpus and 400 of the Amsterdam corpus, spread evenly over each. Half of them run on Osaka and Amsterdam, and the rest pair their own fork with each older one from Spurious Dragon on. Both sides of every comparison must equal the reply of `bevm-signed` for that fork, and the test works out every difference but the state gas from those replies by itself.

## Limits

- One transaction for each run, on chain 1.
- `BLOCKHASH` of a recent block is `unsupported`, because the file has no block hashes.
- It is experimental, and nobody has reviewed its security.
- To pass on the program, include the [notices](../standalone/bevm_native/NOTICES.txt) of its libraries.
- The other limits of the engine and the libraries are those of [`bevm-signed`](standalone.md#limits).
