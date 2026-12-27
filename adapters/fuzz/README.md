# Generated transactions

Compares BEVM with pinned REVM and Geth on whole transactions that nobody chose, on any fork from Frontier to Amsterdam. A workflow does it [every night](#every-night). Every case comes from a seed and a number, so it can be made again alone. The [report](../../evidence/engine-fuzz/report.md) has the results.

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
| `GETH=1` | Also compares every case with Geth. It needs Go 1.21 or later and, the first time, the network |
| `EELS=DIR` | Asks the specification about every difference and every 50th case (`--judge-every`) |
| `BEVM_TX=PATH` | Tests this engine instead of the checkout's |
| `--start N` | Goes on from case `N` of the seed |
| `--stop` | Ends after the first batch with a difference |
| `--known REGEX` | Counts differences that start like this as `known`: neither saved nor a reason to exit 1. The night takes the [known causes](#known-causes) |
| `--jobs`, `--batch`, `--shrink SECONDS`, `--keep` | Processes, cases per process, time to cut down a difference and saved cases of each kind |

## Cases

[generate.py](generate.py) makes four contracts, some other accounts, a block and one signed transaction of type 0 to 4. A small compiler tracks the stack height, so that most code runs. It writes storage, transient storage, logs, branches, loops, calls of all four kinds, precompile calls with [published inputs](../precompile/tests/cli.rs), creations with nested init code, delegations and SELFDESTRUCT. About one contract in eight is then damaged. About one transaction in eight gets one or two faults that should make it invalid. A quarter of the accepted ones run again with a gas limit at or below what they used.

On Amsterdam a third of the transactions have a reserve for state gas, often one that ends near the price of a slot, an account or a delegation. Others have a gas limit that runs out among their delegations. Contracts also borrow: one pays for a slot, and a contract that it calls clears it. Some creations have the largest code or init code.

`FORKS` in the generator holds everything that depends on the fork, and the comment above it explains each key. `older` makes the entries of the forks before Osaka by leaving out what came later. The compiler writes another opcode with the same stack effect for one that is missing. Those forks also get what only they can have: a difficulty, empty accounts, free transactions, legacy signatures without a chain, and on Frontier a high `s`. No account there has EIP-7702 code, because REVM would follow it.

## Comparison

A case is `agrees`, `refused` (both name the same reason), `unnamed` (both refuse, and one reason has no name in the [tables](../state/README.md#scoring)), `unsupported` or `differs`. The five add up to `transactions`. A crash, a timeout, a missing reply and a malformed one count as `differs`. Exit 0 allows `unsupported` cases, so read their count.

The counts with REVM are under `outcomes`, those with Geth under `geth`, and those of the specification's sample under `eelsSample`.

Both engines must give the same status, gas, output, logs, whole allocation and state root. The Blood trie hashes BEVM's state and the Python one REVM's. Geth's allocation is read back from its own trie, and its root isn't compared again.

A saved case holds the input line, both replies and the case's recipe. The first of each kind is also cut down, as `*-small.json`: fewer accounts, slots, list entries and bytes, as long as it still differs in the same way. A case that an engine never ends is not, because each smaller one could take as long.

With `EELS` a saved case also has the specification's reply, the engines that it agrees with, and `ours`. That is true if the specification agrees with the other engine against BEVM, and no engine that was asked contradicts it. Then it is one kind of difference, whichever engines show it.

### Known causes

A difference that is explained gets the name of its cause before it, such as `account with only storage: gasUsed`. The table `KNOWN` in [fuzz.py](fuzz.py) lists them. **A name is only given if the cause explains the whole difference**, so a second one in the same transaction still shows.

| Name | Cause | What must hold |
|---|---|---|
| `account with only storage` | [#111](https://github.com/mazshakibaii/bevm/issues/111): BEVM refuses to create there, as EIP-7610 says, and the others create | Without that storage the engines agree. BEVM's reply is what the other engine gives if the account also has a nonce, which every engine refuses |
| `empty account 3` | REVM and Geth delete an empty account 3 that a failed transaction touched. BEVM and the specification keep it | The replies are equal but for that account |
| `gas limit over 32 bits` | REVM accepts a gas limit over 2^32 - 1 on Amsterdam | The engines agree on the same transaction with a limit of 2^32 - 1 |
| `named like the specification` | Both refuse and name different faults | The specification names BEVM's |
| `no name in the specification` | The same | The specification can't decode the transaction |
| `integer too wide` | BEVM's decoder names an integer over its type first | That integer is over its type |

The second and the third excuse BEVM because it follows the specification, so they never explain a difference from the specification itself. The last three need `EELS`. Without it such a difference starts with `refusal:`.

To add a cause, write its check into `cause` in [fuzz.py](fuzz.py), its name into `KNOWN`, and a test with a second difference in the same transaction.

## Every night

[generated.yml](../../.github/workflows/generated.yml) runs `night` on `main` at 02:23 UTC, and when somebody starts it. It compares for 35 minutes on a hosted runner of GitHub, which is free for a public repository. Osaka and Amsterdam get a quarter of the time each, and the 13 older forks share the rest. BEVM meets REVM and Geth on every transaction, and the specification on every 50th and on every difference.

**The night only shows bugs of BEVM.** A difference can also be a consensus bug in REVM or Geth that their maintainers don't know, and a ready example would tell everybody first. So a case appears only if it is `ours`, as [above](#comparison). If the specification sides with BEVM, with nobody or gives no answer, the files, the summary, the log and the issue say only that a night needs a private look. All counts would show on which fork, so that night publishes only its commit, its seed and the range of each fork. This can also hide a bug of BEVM, when REVM or Geth is wrong in the same transaction for a known cause. The log also leaves out what the engines print.

This only avoids handing out an example. **The seed is public**, like the rest of the range, so anyone can run the same cases and find it.

| Result | What you see |
|---|---|
| No new difference | Green |
| A new bug of BEVM | The job `new difference` is red. It opens an issue with the reduced case, or names the open one. The job `compare` stays green |
| Any other new difference | The same job is red. One issue asks for a [private look](#a-private-look), without details |
| The run failed | The job `compare` is red, its summary starts with "The run failed", and no issue is opened. The files have the cases of BEVM's bugs that it found before, and the summary says if something needs a private look |

- **Range.** The seed is `night-RUN-ATTEMPT`, with the id that GitHub gives to one run only, so no range comes twice. The summary of the run and `night.json` have the commit, the seed and the number of cases on each fork. The files stay for 90 days.
- **Not compared.** Unless something was hidden, the summary counts every `unsupported` transaction by its reason. If an engine breaks or gives no verdict on half of a fork's transactions, the run has failed.
- **Same cause** means the same differing fields, whichever engines show them. Two causes with the same fields share an issue, so look at every saved case. A closed issue doesn't count: the next one links to it. One night opens five issues at most, and the one for a private look.
- **An engine that never ends** can't use up the night. Every program's time is capped by what is left, and the cases that were on their way when it ran out are counted as not compared.
- GitHub stops scheduled workflows of a public repository after 60 days without a commit. Start it by hand or enable it again on the Actions page.

### A private look

The issue has the commands. On the commit of that night, with the files of its run in `NIGHT`, this makes the same cases and follow-ups on every fork, without a time limit, and saves every difference. It also runs those that the night had no time for:

```sh
GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR night NEW_DIR --again NIGHT
```

A night that failed may lack the file of its last fork. For the first one without a file, use `run --fork FORK --seed SEED --batch 50` with a `--cases` of your own.

`NEW_DIR` is private. If the bug is in REVM, Geth or the specification, report it to that project privately, by its security policy, and write nothing about it in this repository until that project has published it. If it is BEVM's after all, open an issue with the case.

### By hand

With a seed that nobody used. This too shows only bugs of BEVM, and `--again` shows the rest:

```sh
GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR night NEW_DIR --seed NEW --seconds 600
```

## Geth

[geth](geth/main.go) runs one transaction on one allocation with Geth v1.17.12, the version of the [workload oracle](../../experiments/workloads/oracle/README.md). `go.sum` pins it and every library. Geth has its own decoder, signer recovery, state and precompiles, and most of its precompile code is not REVM's. The adapter names Geth's refusals as the test suite does. `go test` checks it on transactions worked out by hand.

On the official fixtures it executes every transaction of every fork as they say, but for one BLOCKHASH case on each fork before Prague. On Amsterdam it names three refusals otherwise. To repeat that, give `BUILD_DIR/geth` to [corpus_score.py](../state/README.md#full-osaka-corpus) as the engine.

## The specification as a judge

[eels.py](eels.py) runs one case through its fork's code in the Execution Layer Specification. It needs a checkout at the commit of the pinned tests and the libraries of [eels.txt](eels.txt), which `bash adapters/fuzz/eels.sh NEW_DIR` fetches. Then set `EELS=NEW_DIR`.

## Planted faults

`bash adapters/fuzz/faults.sh BUILD_DIR NEW_DIR [CASES] [SEED] [Osaka|Amsterdam]` plants twelve faults in copies of the engine, one at a time, and prints how many cases it took to find each. Osaka and Amsterdam have twelve of their own, and the older forks have none.

With seed `night-1-1` it found all 24 on 27 December 2026. The rarest took 4,179 cases on Osaka (`transient-survives-revert`) and 2,351 on Amsterdam (`selfdestruct-burns-balance`), and no other more than 1,273. A night should do more cases than that, but it depends on the runner, so compare them with the range in its summary. A fault that rare can escape one night and show in the next.

## Limits

- BEVM's answers come from `revm-precompile` here, so agreement with REVM on a precompile's result proves little. Geth is the second opinion.
- Sender and authority recovery on BEVM's side is Python's, as in [blood.md](../state/blood.md).
- The bridge runs a transaction again for each new precompile answer. One with hundreds can pass its 200 seconds, or 490 in a night, and then counts as `bevm broken`. A night also stops waiting for a case after 480 seconds, or earlier if less time is left. One with more than 1,024 is `unsupported`.
- No input has a block hash. BLOCKHASH of an ancestor is `unsupported` in both engines.
- REVM checks a transaction with two faults in another order than the specification. Only `EELS` can say which name is right.
