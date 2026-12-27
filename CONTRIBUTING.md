# Working on BEVM

Start with the [build guide](docs/build.md). For a bug report, include a minimal synthetic example, the expected result and the revision you tested. For a pull request, link the issue and list the checks you ran. Branches, commits and pull request titles follow [Conventional Commits](AGENTS.md#branches-and-commits). Run `bun install` once to check your messages as you commit.

## Which check to run

| You changed | Run | Time on 8 CPUs |
|---|---|---|
| Documents, Python adapters or tests | `bash tools/ci/verify.sh`. It names every native test that it skips | 1 to 2 minutes |
| Blood code | `. "$S/env"`, then `blood test FILE_tests.blood --engine native`. Before a commit `blood check`, `blood lint` and `blood test` | Seconds, the last under a minute |
| An opcode | Also `framebuild` and `python3 -B -m unittest tests.test_vm_random tests.test_frames`, against REVM | Seconds |
| `core/`, before a review | Also `bash tools/release/verify.sh NEW_DIR --prepared "$S" --build-only` on a clean commit. Copy its `engine.sha256` to `evidence/release-readiness/` and commit it | About a minute once prepared |
| Anything but documents | CI runs `tools/release/verify.sh` and [`tools/release/standalone.sh`](docs/standalone.md#test) on the pull request, without [what an earlier push already proved](docs/release.md#what-ci-doesnt-repeat). Run them yourself to look into a failure | About 11 minutes in CI |

Every night a [workflow](adapters/fuzz/README.md#every-night) also compares new generated transactions with REVM, Geth and the specification, apart from any pull request. A difference that no known cause explains makes it red. A bug of BEVM gets an issue with a small case, and anything that could be another project's bug only gets a request to [look at it privately](adapters/fuzz/README.md#a-private-look).

`bash tools/evm/prepare.sh "$S"` makes `$S/env` once. It takes four to five minutes and downloads 945 MB. See [EVM replay](docs/evm-replay.md) for the tools it needs. The `BEVM_FRAME` in that file exists only after `framebuild`, and until then `tools/ci/verify.sh` stops and says so. [tools/release/verify.sh](tools/release/verify.sh) builds its own programs and sets every path itself.

`blood lint` warns about a public function that only tests use if its package has an `entry`. Libraries such as `core/bevm` and `core/eth_tx` have none, so look for those functions yourself.

**A skipped test is not a pass.** The quick checks skip the native tests. Only the release verification proves that they ran. CI requires it for every pull request [in its scope](docs/release.md#ci).

If the binary hashes change, check the [toolchain](docs/release.md#ci) first. For an intentional change to the binaries, record the new hashes as in the table above.

## Where things are

| Path | What it is |
|---|---|
| `core/bevm`, `core/bevm_frame`, `core/bevm_tx` | The engine, and its frame and transaction programs. `frame.blood` defines each instruction, `run.blood` is the [fast path](docs/adr/0002-reference-step-and-fast-path.md) |
| `core/eth_tx`, `core/eth_tx_cli`, `core/eth_trie`, `core/eth_trie_cli` | Transaction decoder and its program, trie roots and their program |
| `core/bevm_block` | [Whole blocks](docs/adr/0017-whole-blocks.md) from Paris to Amsterdam: `run_block` runs one and compares it with its header |
| `core/bevm_pure` | Optional [precompile backend](docs/adr/0008-pure-blood-precompiles.md) in Blood. Its arithmetic is in `core/eth_hash` and `core/eth_modexp`, a whole program in `core/bevm_pure_example` |
| `core/transfer` | The runnable example in the README |
| `standalone/block_example` | The example of the [guide to blocks](https://bevm.aorta.network/blocks). `tools/ci/embed.sh` runs it in an outside project |
| `examples/embed` | A project outside the workspace that installs `bevm` from Git. `bash tools/ci/embed.sh` proves that HEAD installs that way |
| `core/hosted`, `core/probe` | A test harness for the host API, a compiler check |
| `standalone/` | The optional [standalone program](docs/standalone.md) and its tests |
| `standalone/bevm_native` | The installable [package](docs/adr/0007-native-backend-package.md) of linked precompiles and signer recovery. `native/libbevm_native.a` is a prebuilt binary for x86-64 Linux. Whoever changes `native/`, or a library in it, must [rebuild it](standalone/bevm_native/README.md#the-archive) in the same commit. The release check stops if it does not match its sources |
| `standalone/block` | The program that runs the official [block tests](adapters/block/README.md) in `standalone.sh`. Build it with `blood build bevm_block_cli.main --release -o engine` |
| `standalone/diff` | [`bevm diff`](docs/fork-diff.md), which runs one transaction under two forks and shows what differs. `standalone.sh` runs its `test.sh` |
| `adapters/` | Programs and scripts around the engine: REVM, Geth, [precompiles](docs/adr/0003-precompiles-by-restart.md), fixtures, scoring, [generated transactions](adapters/fuzz/README.md) |
| `tests/`, `core/*/*_tests.blood` | Python tests at the command line, Blood tests inside the engine |
| `tools/release/` | Verify, pack and list third-party code. See the [release guide](docs/release.md) |
| `docs/adr/` | Why it is built this way. `unsupported` has [its own rule](docs/adr/0004-unsupported-is-not-a-result.md) |
| `parity/` | The frozen kit. Never edit it |
| `evidence/`, `experiments/` | Results and scripts for the revisions each report names |
| `apps/docs/` | [Developer site](apps/docs/README.md) and its browser tests |

## Adding an opcode or a rule

1. Write the failing test. Take the expected value from the specification, EELS or plain integers, never from an engine.
2. Implement it in `Frame.step` or its handler. If it belongs on the fast path, add it to `run.blood` too.
3. Leave anything that cannot be judged yet as `unsupported`.
4. Run the checks above and put the numbers in the pull request.
