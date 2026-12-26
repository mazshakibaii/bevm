# Amsterdam state tests (#93)

**Question.** Does BEVM pass every Amsterdam `state_test` in the pinned EELS release through both programs, and can the release checks afford to run them?

**Answer.** Yes. `bevm-tx` and `bevm-signed` each pass **16,907 of 16,907**, and still 14,664 of 14,664 for Osaka. The release checks now run both corpora on both programs. By CPU time that costs about the same as Osaka alone did. This is a result on one frozen selection of single transactions. It is not a claim about blocks, or that the engine is ready for mainnet's Amsterdam.

## Results

| Check | Expected | Observed |
|---|---:|---:|
| Amsterdam, `bevm-tx` with the precompile bridge | 16,907 | 16,907 pass: 15,872 accepted, 1,035 refused for the expected reason |
| Amsterdam, `bevm-signed` | 16,907 | 16,907 pass, the same rows |
| Osaka, both programs | 14,664 each | 14,664 each. The rows are byte for byte those of [earlier replays](../sprint/verify.md) |
| Blood trie on every accepted state of `bevm-tx` | Equal to the Python trie and EELS | Equal |
| Precompile addresses that the backend answered in each corpus | 18 | 18 |
| Fail, unsupported, error, crash, timeout, missing | 0 | 0 |

**What a line needs.** `fork` is `Osaka` or `Amsterdam`, spelled so. Any other name is `unsupported`. Amsterdam requires `slotNumber` in `env`, and Osaka refuses it as malformed, like the [REVM adapter](../../adapters/state/revm/README.md). 169 of the 16,907 cases have a slot number other than 0, and one has 2^64 - 1.

**Blob price.** Without an option, each line uses its fork's update fraction: 5007716 on Osaka and 11684671 on Amsterdam. `--blob-fraction N` of `bevm-signed` replaces it for every line, whatever its fork. The corpus can't show a wrong fraction, so tests with hand-worked prices do.

**Decoder.** One decoder serves both forks, because EELS has the same transaction types and the same encoding in both.

## Controls

| Control | Result |
|---|---|
| **Engine fault:** `bevm-tx` built with 2,999 instead of 3,000 gas for a cold account on Amsterdam | 5,674 Amsterdam cases fail, and `replay.sh --check DIR amsterdam` refuses the run. Osaka still passes 14,664, so its corpus alone would have missed this |
| One gas unit too many in one reply, in every replay | That case fails as `gas-used` |
| Another reason for one refusal, in every replay | That case fails as `wrong-exception` |
| `gas`, `post`, `unsupported` and `crash` on `bevm-signed`, for each fork, in every run | Each fails its case for that cause |

The tests of the input lines were seen failing before the change.

## Time

Most of a run goes to starting Python and hashing states, not to the engine. Every batch starts its programs again. So the release checks now use batches of 512, and run the two corpora side by side with half the jobs each. The time limits didn't change. They apply to a batch, so each case now has a smaller share. The slowest batch took 7 s of its 55 on this busy machine.

| CPU seconds | Osaka alone, batches of 64 (before) | Both forks, batches of 64 | Both forks, batches of 512 (now) |
|---|---:|---:|---:|
| `bevm-tx`, in `replay.sh` | 375 | 778 | 392 |
| `bevm-signed`, in `standalone.sh` | 196 | 419 | 127 |

- **Estimate for CI.** A recent run on 4 CPUs took 141 s for the first row and about 75 s for the second. At that rate the replay gets about 6 s longer, plus 5 s for its new controls, and the standalone part gets about 20 s shorter. Keeping the batches of 64 would have added about 4 minutes. This has not run in CI yet.
- **Here,** with 4 CPUs shared by several other jobs and a load of 9 to 12, `replay.sh` took 297 s: 104 to build and 181 for both corpora. The tests of the standalone program took 177 s.

## Has the specification changed since `tests@v21.0.3`?

Read on 26 December 2026. The release is of 20 November (`391d8a05d5cb182542ac7e7330c858b6ee03f990`) and is still the newest full one.

**EELS: no rule changed.** Up to [`a7c0f8f`](https://github.com/ethereum/execution-specs/commit/a7c0f8f66608c9c4d0f0a77a03abfdb3754adb58) of 23 December, `src/ethereum/forks/amsterdam` differs in two comments: [what a header's gas used means](https://github.com/ethereum/execution-specs/commit/6d91dc40b) and [the least block gas limit](https://github.com/ethereum/execution-specs/commit/c4b85cc5c). The rest of the work there is on the fork after Amsterdam.

**EELS has newer tests that the release lacks.** The one that says most about an engine [spends a state gas refill in the same basic block](https://github.com/ethereum/execution-specs/commit/a7c0f8f66608c9c4d0f0a77a03abfdb3754adb58). Worked by hand from the constants in EELS, its transaction needs 137,286 gas, uses 127,286 and fails with one gas less. BEVM gives the same. The [SLOTNUM](https://github.com/ethereum/execution-specs/commit/fe2dd431a) and [DUPN and SWAPN](https://github.com/ethereum/execution-specs/commit/1041d13f2) tests were tightened. Those were not run.

**EIPs: wording only, as far as a transaction goes.**

| EIP | Change since the release |
|---|---|
| [7773](https://github.com/ethereum/EIPs/commit/8df5e3ce), the fork's list | In Last Call until 31 December. [Hoodi's time was added](https://github.com/ethereum/EIPs/commit/b8ced4e5). Sepolia has had the fork since 6 October and Hoodi since 15 December. Mainnet still has no time |
| [2780](https://github.com/ethereum/EIPs/commit/5310a31a) | Says that the floor is the one of EIP-7976 and 7981, and that a delegation's target is no longer warm from the start |
| [7778](https://github.com/ethereum/EIPs/commit/ade9e9ca) | Drops an example that contradicted the rule. About blocks |
| [7928](https://github.com/ethereum/EIPs/commits/master/EIPS/eip-7928.md) | Four edits to what a block access list records. BEVM didn't build one at this commit, and [does now](../block-access/report.md) |
| [8024](https://github.com/ethereum/EIPs/commit/31f68107) | Says "exceptional halt" instead of "reverts" for two invalid operands, and [renumbers the steps](https://github.com/ethereum/EIPs/commit/875fcf6d) |
| [8037](https://github.com/ethereum/EIPs/commit/514f00c3) | Says that a creation at an address with storage only is undone together with its state gas, and that the prices are final |
| [8038](https://github.com/ethereum/EIPs/commit/b0c9c52b) | Says that `SELFDESTRUCT` pays for writing an account only if the beneficiary is dead |
| [8282](https://github.com/ethereum/EIPs/commit/a6b4c9f4) | Builder requests. About blocks |

7708, 7843, 7954, 7976, 7981, 7997, 8246 and [8135](https://eips.ethereum.org/EIPS/eip-8135), which sets the blob fraction, have not changed. The clarified rules are the ones that EELS already had.

## Inputs and pins

- **BEVM** `bcca5ccae68732f21672a3b46b70a0f75f013d65`, clean. **Blood** 0.0.22.
- **Corpora:** [Osaka](../osaka-corpus/summary.json) and [Amsterdam](../amsterdam-corpus/summary.json), from EELS `tests@v21.0.3`.
- **Results SHA-256:** Amsterdam `38b5732792f372a356eed3b69c0183bfa426eac88b2c0c1ff64250dea80dd17d`, Osaka `33667809a75d705a306d8e0e54021c0385088a2cfac0e00d9a2b156112642f64`. Each is the same for both programs and for every batch size.
- **Programs SHA-256:** `bevm-tx` `b5669a6d0e5a8f103d589c614fea21a20854d30be0dbf2ae6ff971797d333c19`, `bevm-signed` `1e89caf5c94baae3c6a749c863f740ee58532d5af41de30b0ecf94874e787bd4`.
- **Host:** Linux x86-64, 4 CPUs, Python 3.13.

## Replay

[EVM replay](../../docs/evm-replay.md) prepares everything under `$S`.

```sh
. "$S/env"
S=$S bash evidence/sprint/replay.sh NEW_DIR                       # both forks, bevm-tx
S=$S bash evidence/sprint/replay.sh --check NEW_DIR/amsterdam amsterdam
bash tools/release/standalone.sh OTHER_NEW_DIR --prepared "$S"    # both forks, bevm-signed
```

## Limits

- **`standalone.sh` did not finish in one run.** GitHub answered a download of its pairing test vectors with 429. That test then passed on its own, and the corpora and tests of the signed program ran on the same binary with `standalone/tests/run.sh`. `tools/release/verify.sh` was not run.
- Generated Amsterdam transactions are in [their own report](../engine-fuzz/report.md#amsterdam), and not in the counts above.
- Each case is one transaction on chain 1. Block gas totals and builder requests are not covered, and [block access lists](../block-access/report.md) have their own report.
- The fixtures publish no return data, and no split between ordinary gas and state gas.
- If a transaction breaks several rules at once, the reason can differ from EELS. The decoder looks for a missing blob or authorization before the engine compares fees and gas. No case in either corpus shows it. [Since then](../engine-fuzz/report.md#two-faults-after-issue-109) the reasons agree.
- `bevm-tx` and REVM use the same precompile library. The fixtures are the independent check.

**Next decision.** None for the owners. Read the specification again when mainnet's time is set.
