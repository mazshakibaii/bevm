# Draft release notes: BEVM Osaka execution prototype

**Draft for a private prototype.** Nothing has been published. No version has been assigned and no licence chosen for BEVM's own code. All nine investment gates remain open. Use synthetic data only. The [release process](docs/release.md) covers packaging and [who decides](docs/release.md#who-decides).

## What it does

BEVM takes one signed transaction, a block environment and the accounts it needs, and runs the transaction under Ethereum's Osaka rules. It returns acceptance or a rejection reason, gas used, logs and the resulting state. State roots are computed from that result.

- **Transactions:** legacy, access list (type 1), EIP-1559 (type 2), blob-carrying (type 3) and set-code (type 4). Chain ID 1 only.
- **Execution:** Osaka opcodes, nested calls, contract creation, reverts, refunds, transient storage, `SELFDESTRUCT` and EIP-7702 delegation.
- **Precompiles:** all 18 Osaka addresses, through a separate Rust program.
- **Missing data:** an unlisted input or an engine limit gives `unsupported`. It is never reported as an Ethereum rejection.

## Test coverage

Expected results come from the pinned Ethereum fixtures, EELS `tests@v21.0.3`. These results were recorded on one x86-64 machine with the current engine. The [readiness report](evidence/release-readiness/report.md) has the tested commit, hashes and limits.

| Osaka selection | Passed |
|---|---:|
| `state_test`: execute a transaction, compare the outcome and state | 14,664 of 14,664 |
| `transaction_test`: decode a transaction or reject it | 94 of 94 |
| Parity kit smoke frames | 235 of 235 |

### State tests by transaction type

| Type | Accepted | Invalid |
|---|---:|---:|
| Legacy | 11,445 | 75 |
| 1, access list | 485 | 239 |
| 2, EIP-1559 | 679 | 226 |
| 3, blob | 518 | 194 |
| 4, set code | 722 | 81 |
| **Total** | **13,849** | **815** |

"Accepted" means the transaction is valid. Its execution may still revert or halt.

### State tests by family

All of these ran under **Osaka** rules. A fork name is the fixture folder, usually the fork that introduced the feature. It does not mean BEVM was tested under that fork's rules.

| Fixture folder | Cases | Examples |
|---|---:|---|
| `ported_static` | 6,449 | Older general state tests: memory, storage, calls, stack |
| `prague` | 2,254 | BLS12-381, set-code transactions, calldata cost |
| `cancun` | 1,252 | Blobs, transient storage, `MCOPY`, `SELFDESTRUCT` |
| `osaka` | 1,231 | `CLZ`, P-256, MODEXP limits, transaction gas cap |
| `frontier` | 1,090 | Opcodes, creation, precompiles |
| `istanbul` | 852 | Storage gas, BLAKE2 |
| `byzantium` | 602 | BN254, `STATICCALL`, MODEXP |
| `berlin` | 581 | Access lists, cold and warm access |
| Six smaller folders | 353 | `constantinople` 114, `spurious_dragon` 87, `shanghai` 82, `mpt` 55, `homestead` 9, `london` 6 |

### Not covered

- **Block fixtures:** none of the `blockchain_test` formats, including the engine, reorg and sync ones, are run.
- **Other forks:** the transaction engine accepts Osaka only. The frame interpreter has some Prague rules with small tests, but no scored corpus. Nothing earlier or later is implemented as a profile.
- **Block features:** system calls, withdrawals, receipt roots, consensus, networking, RPC and a database.
- **Blobs:** transactions that carry the blobs themselves (the network wrapper) are `unsupported`. Blob proofs on transactions are not checked. The point evaluation precompile is available.
- **Return data:** the state fixtures publish none, so the corpus cannot check it.
- **Decoding:** the 94 `transaction_test` rows contain one valid transaction and no types 1 to 3. The state tests and our own examples cover the rest.
- **Other testing:** fuzzing against the full engine, a second machine and production workloads.

Passing this selection does not show general Ethereum equivalence.

## Compared with REVM

**REVM remains the recommended default.** BEVM was faster in the current transaction test, but that is one machine and four synthetic workloads. The [first comparison](evidence/comparison/report.md) predates the optimized interpreter, and its planned speed test was inconclusive.

- **Transaction timings.** The [#54 test](evidence/transactions/performance/report.md) ran engine `9b908ce`. It executed a block of 256 synthetic transactions 1.62× as fast as REVM, with a 95% interval of 1.56–1.67. Signature recovery, block validation and trie roots were outside the timer.
- **Earlier frame timings.** A [previous engine](evidence/performance/revm.md) used the same four synthetic frames on one VM. The first noise check failed. The permitted retry passed, with Blood taking 26.3% less time on the arithmetic loop and 45–64% less on the three tiny frames. Frame setup and code analysis may account for some of the tiny-frame difference. We did not isolate those costs or repeat this test with the current engine.
- **Compatibility.** Callers that construct a frame directly need the new `scanned` field. The `starts` cache now marks verified jump destinations in the scanned prefix. See the [API change](evidence/performance/build.md#framestarts-and-framescanned).
- **Safety:** Blood and Rust compilers caught the same 4 of 7 planted faults.
- **Agent work:** on two small tasks Rust was quicker to write and build. Blood programs were about 35% smaller.

## Before any release

- **Gates:** all nine are open. Only the [owning roles](docs/release.md#who-decides) can close them.
- **Licence:** BEVM has none, and the notices of linked dependencies are not collected. The [inventory](third_party/inventory.md) lists what they declare.
- **Review:** no independent security review or sign-off exists.
- **Package:** the host must verify and pack the final merged commit. The package checksums belong in the issue, not here. The existing private preview is an older, separate package, and these notes do not describe it.

## What you have to trust

| Part | Role and limit |
|---|---|
| Blood 0.0.21, Clang and LLVM | Compile the engine. Blood is pre-alpha |
| Rust `revm-precompile`, from pinned REVM v120 | Does all precompile arithmetic. Blood checks the reply's shape and gas bound, not the answer |
| Python and pinned libraries | Recover senders and set-code signers, run the bridge and score fixtures. Packages are pinned by file hash |
| EELS fixtures | Supply the expected results |

REVM uses the same precompile library, so agreement between the two engines is no evidence about that arithmetic. The bridge reruns the whole case after each precompile answer, which suits tests and not production. The [precompile guide](docs/precompiles.md) lists its limits. There has been no independent security review.

## Set it up

You need Linux on x86-64 with an x86-64-v3 CPU, about 4 GB of disk and the [listed tools](docs/evm-replay.md#prerequisites). No account or credential is needed once you have the source. The first run downloads a 945 MB fixture archive.

```bash
S=/tmp/bevm-env                                   # absolute and outside the checkout
bash tools/release/verify.sh /tmp/bevm-verified --prepared "$S"   # use a new directory
```

This prepares the dependencies, builds the engine, runs every required test and the whole replay, and fails if any of them did not run or pass. It needs a clean checkout. `bash tools/ci/verify.sh` alone skips the native tests when no binaries are set, so a green result there does not test the native engine.

**arm64:** the pinned Blood installer accepts it, but the replay setup refuses it and no engine result is recorded.

**Coding agents:** start with [AGENTS.md](AGENTS.md) and the [build guide](docs/build.md). The required skills are in the checkout.

## Where it came from

- **Fixtures:** EELS commit `391d8a05`. The archive's size and SHA-256 are in [release.json](parity/data/release.json) and checked before use.
- **REVM:** v120, commit `6b2e655b`, built with the committed Cargo lock files.
- **Blood:** release 0.0.21, checked by SHA-256 in the [installer](tools/blood/install.sh).
- **Tested revision:** engine commit `9b908ce`, verified as part of `b95f259`. The Blood binary hashes are in [engine.sha256](evidence/release-readiness/engine.sha256), and the [readiness report](evidence/release-readiness/report.md) says what ran. Rust binaries embed build paths, so their hashes can differ between directories.
- **Bundled skills:** sources and their MIT licences are in [third_party](third_party/README.md). Those licences do not cover BEVM.
