# Build and verification

[CONTRIBUTING.md](../CONTRIBUTING.md) says which check fits which change. This page has the details.

Run every command from the repository root on Linux.

| To do this | You need |
|---|---|
| Run the offline checks | Python 3.11+, Bash, GNU coreutils. No packages, network or credentials |
| Check or test Blood code | Also Git, jq, curl and the pinned compiler below |
| Build, test and replay the engine | The [replay prerequisites](evm-replay.md#prerequisites). x86-64 only. `bash tools/release/verify.sh NEW_DIR` does [all of it](release.md) |

Coding agents need the same tools and no accounts. Read [AGENTS.md](../AGENTS.md) and the [local Blood skill](../.agents/skills/blood/SKILL.md) before editing Blood code, and give each parallel checkout its own store. `$S/env` from the replay setup does that.

```bash
bash tools/ci/verify.sh
python3 tools/slices.py brief 1
```

The GitHub-backed queue also needs a signed-in GitHub CLI on the host. `python3 tools/slices.py ready` is read-only. A worker can read its [snapshot](../discovery/) without signing in.

## Pinned Blood

[Blood 0.0.21](https://github.com/anomalyco/blood/releases/tag/v0.0.21) is pinned in [workspace.blood](../workspace.blood) and the [baseline metadata](../parity/data/baselines.json). The [installer](../tools/blood/install.sh) supports Linux x86-64 and arm64 and checks the release SHA-256 before unpacking. It redownloads the release to compare an existing installation and preserves any mismatch. It leaves the user's global toolchain untouched. Use a supported x86-64-v3 CPU on x86. The quick CI job checks the compiler, VM test and lint. The [native job](release.md#ci) builds and tests the release binaries. Native builds were tested with Clang 18 and libLLVM 20.1 on x86-64. Record Clang, linker, target and code-generation flags with any native result.

```bash
bash tools/blood/check.sh
# For interactive work in this shell
bin=$(bash tools/blood/install.sh)
export PATH="$bin:$PATH" BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off
blood --version
blood test --engine vm
```

[The probe](../core/probe/probe_tests.blood) checks one fixed integer expression in a capability-free package. It proves the toolchain can run a test. It says nothing about the EVM. A `--engine vm` run on x86-64 validates neither native code nor arm64: the installer accepts arm64, but no engine result has been recorded there.

## Frame engine

[core/bevm](../core/bevm/frame.blood) holds the interpreter, state, calls and transactions. The `bevm-frame` program built from it runs one frame and covers every opcode that needs no host. `bash adapters/replay.sh NEW_DIR` builds it and pinned REVM from clean state, checks the S03 traces and opcode tests, and requires 235/235 kit smoke frames from both engines. It needs network access. With two built executables, run the checks alone:

```bash
export BEVM_FRAME=/path/to/bevm-frame REVM_FRAME=/path/to/revm-frame
python3 -B -m unittest discover -s tests
python3 -B adapters/smoke.py "$BEVM_FRAME" "$REVM_FRAME" "$(mktemp -d)"
```

[run.blood](../core/bevm/run.blood) is the fast path that `execute`, `execute_in` and `execute_calls` use for common opcodes. `Frame.step` stays the reference. With a host it also runs KECCAK256, SLOAD and the opcodes that push a word of the call or the block, for which `Frame.step_in` is the reference. [ADR 0002](adr/0002-reference-step-and-fast-path.md) explains why. Change an opcode in both, then run `blood test core/bevm/run_tests.blood core/bevm/run_depth_tests.blood` in both engines, which compares them. Most tests without a host try every gas amount a program can use, and the depth tests try the stack depths. Tests with a host use selected amounts around the prices. `--trace` uses `Frame.step` only, so `compare.py` also runs both engines without it and compares those results. Create frames with `Frame.new` or `Frame.with_buffers`, and see the [changed `Frame` fields](../evidence/performance/build.md#framestarts-and-framescanned) if you read `starts`. The [host checks](../evidence/performance/host.md) ran it on the Osaka corpus without the precompile backend. To time a change against an older commit, use the [Blood-only tools](../evidence/performance/report.md#reproduce).

Two parts of the engine save repeated work. Neither changes a result, a price or the public API.

- **Jump targets.** A byte is an instruction if no PUSH in the 32 bytes before it could reach it, so most jumps need one vector comparison. The fast path decodes from a nearby instruction for the rest, up to as many bytes as the code has, and then leaves them to `Frame.step`. Its notes are in the private `Jumps`. `Frame.starts` and `Frame.scanned` mean what they did, but stay empty until `Frame.step` has to decide a jump.
- **Hashes.** `State` remembers KECCAK256 of 64 byte inputs, the shape of a Solidity mapping key, in at most 1,024 rows (96 KiB). See [hashes.blood](../core/bevm/hashes.blood). The table lives as long as the `State` and holds no state itself. Its hit rate depends on the workload, so say so when you publish a timing.

While developing, `blood build --dev` rebuilds one program in about half the time. If you rebuild several programs after each edit, there is an opt-in script that keeps a warm store for each. It also deletes the old program when its build fails, which plain `blood build` does not.

```bash
. "$S/env"                                           # from this checkout's root
bash experiments/performance/build/build.sh OUT_DIR   # bevm_tx, bevm (which is bevm-frame), eth_tx and eth_trie
```

To build only some of them, add their names. The [build study](../evidence/performance/build.md) has the timings, controls and limits. Start from empty stores and caches for evidence.

Without `BEVM_FRAME` and `REVM_FRAME` the native tests skip, so a green `verify.sh` does not show that the engine works. [EVM replay](evm-replay.md) prepares every dependency and runs the whole frozen Osaka corpus. Through these executables, opcodes that need a host, such as SLOAD and CALL, report `unsupported`. So does memory above 64 MiB. See the [evidence](../evidence/frames/report.md).

The library entry `execute_in` adds state, logs and the environment. See the [host API](host-api.md) and its [evidence](../evidence/state-frames/report.md). Run `blood test` in both engines to check it. For the fixed native harness, run `blood build hosted.cli.main --release -o /path/to/bevm-hosted`, then `BEVM_HOSTED=/path/to/bevm-hosted python3 -B tests/test_vm_hosted.py`.

## Parity

Run the [original kit commands](../parity/README.md) from `parity/`, resolving built adapters against the repository root. Keep `fixtures.tar.gz` and benchmark runs out of Git. Validate manifests and result identities before comparing performance. The [paired benchmark](../parity/docs/Benchmark.md) needs two actual executables. The offline checks do not download or execute Ethereum's full fixture release.

To reproduce the original inventory check use `(cd parity && sha256sum -c SHA256SUMS)`. Keep independent baselines and any authorised updates in separate reviewed revisions. GitHub CI packages only the committed files.
