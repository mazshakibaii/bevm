# Generated transactions

Compares BEVM with pinned REVM on whole transactions that nobody chose, on any fork from Frontier to Amsterdam. Every case comes from a seed and a number, so it can be made again alone. The [report](../../evidence/engine-fuzz/report.md) has the results.

```sh
. "$S/env"                                    # docs/evm-replay.md prepares $S
bash adapters/fuzz/run.sh BUILD_DIR run NEW_DIR --seed 1 --cases 1000
bash adapters/fuzz/run.sh BUILD_DIR replay NEW_DIR/01-gasUsed-0-small.json
```

`BUILD_DIR` keeps the programs between runs. `NEW_DIR` gets `summary.json` and the saved cases. Exit 0 means no difference, 1 at least one, and 2 a run that failed.

| Setting | Effect |
|---|---|
| `--fork Berlin` | Makes cases for another fork. The default is Osaka, and `--help` lists the names |
| `--faults N` | Puts `N` faults in every transaction. With `EELS` and `--judge-every 1` this tests which fault BEVM names first |
| `COVERAGE=1` | Builds the REVM adapter with [coverage.patch](coverage.patch) in `BUILD_DIR` and reports the opcodes, precompiles, frame ends and depth that the cases reached. Its replies must equal those of the unchanged adapter |
| `EELS=DIR` | Asks the specification about every difference and every 50th case (`--judge-every`) |
| `BEVM_TX=PATH` | Tests this engine instead of the checkout's |
| `--start N` | Goes on from case `N` of the seed |
| `--stop` | Ends after the first batch with a difference |
| `--known REGEX` | Counts differences that start like this as `known`: neither saved nor a reason to exit 1 |
| `--jobs`, `--batch`, `--shrink SECONDS`, `--keep` | Processes, cases per process, time to cut down a difference and saved cases of each kind |

## Cases

[generate.py](generate.py) makes four contracts, some other accounts, a block and one signed transaction of type 0 to 4. A small compiler tracks the stack height, so that most code runs. It writes storage, transient storage, logs, branches, loops, calls of all four kinds, precompile calls with [published inputs](../precompile/tests/cli.rs), creations with nested init code, delegations and SELFDESTRUCT. About one contract in eight is then damaged. About one transaction in eight gets one or two faults that should make it invalid. A quarter of the accepted ones run again with a gas limit at or below what they used.

On Amsterdam a third of the transactions have a reserve for state gas, often one that ends near the price of a slot, an account or a delegation. Others have a gas limit that runs out among their delegations. Contracts also borrow: one pays for a slot, and a contract that it calls clears it. Some creations have the largest code or init code.

`FORKS` in the generator holds everything that depends on the fork, and the comment above it explains each key. `older` makes the entries of the forks before Osaka by leaving out what came later. The compiler writes another opcode with the same stack effect for one that is missing. Those forks also get what only they can have: a difficulty, empty accounts, free transactions, legacy signatures without a chain, and on Frontier a high `s`. No account there has EIP-7702 code, because REVM would follow it.

## Comparison

A case is `agrees`, `refused` (both name the same reason), `unnamed` (both refuse, and one reason has no name in the [tables](../state/README.md#scoring)), `unsupported` or `differs`. The five add up to `transactions`. A crash, a timeout, a missing reply and a malformed one count as `differs`. Exit 0 allows `unsupported` cases, so read their count.

Three labels mark what the [report](../../evidence/engine-fuzz/report.md) explains. `refusal:` means that both engines refuse and name different reasons. `account with only storage:` means that the difference goes away once such accounts lose their storage (EIP-7610). `empty account 3:` means that it goes away without that account: REVM deletes an empty account 3 that a failed transaction touched, as seen on Spurious Dragon and Berlin. The specification does so only if the transaction succeeds, even when the call to account 3 fails. On Amsterdam REVM also accepts a gas limit over 2^32 - 1, which shows as `bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, revm accepted`.

Both engines must give the same status, gas, output, logs, whole allocation and state root. The Blood trie hashes BEVM's state and the Python one REVM's.

A saved case holds the input line, both replies and the case's recipe. The first of each kind is also cut down, as `*-small.json`: fewer accounts, slots, list entries and bytes, as long as it still differs in the same way.

## The specification as a judge

[eels.py](eels.py) runs one case through its fork's code in the Execution Layer Specification. It needs a checkout at the commit of the pinned tests:

```sh
git init -q DIR/source && cd DIR
git -C source fetch -q --depth 1 https://github.com/ethereum/execution-specs 391d8a05d5cb182542ac7e7330c858b6ee03f990 && git -C source checkout -q FETCH_HEAD
# Not in source, whose pyproject.toml asks for a newer uv.
uv venv -p 3.12 env
uv pip install -p env/bin/python ethereum-types==0.4.1 ethereum-rlp==0.1.7 spec256k1==0.2.3 py-ecc==8.0.0 \
  cryptography==45.0.7 pycryptodome==4.8.0 typing_extensions
```

## Planted faults

`bash adapters/fuzz/faults.sh BUILD_DIR NEW_DIR [CASES] [SEED] [Osaka|Amsterdam]` plants twelve faults in copies of the engine, one at a time, and prints how many cases it took to find each. Osaka and Amsterdam have twelve of their own, and the older forks have none.

## Limits

- Both engines use `revm-precompile`, so agreement on a precompile's result proves little. Its gas and its place in a call are BEVM's own.
- Sender and authority recovery on BEVM's side is Python's, as in [blood.md](../state/blood.md).
- The bridge runs a transaction again for each new precompile answer. One with hundreds can pass its 200 seconds and then counts as `bevm broken`. One with more than 1,024 is `unsupported`.
- No input has a block hash. BLOCKHASH of an ancestor is `unsupported` in both engines.
- REVM checks a transaction with two faults in another order than the specification. Only `EELS` can say which name is right.
