# Build and verification

Use Python 3.11+, Bash, Git, GNU coreutils, jq and curl on Linux. The offline harness uses the standard library. Run from the root.

```bash
bash tools/ci/verify.sh
python3 tools/slices.py brief 1
```

The GitHub-backed queue also needs a signed-in GitHub CLI on the host. `python3 tools/slices.py ready` is read-only. A worker can read its [snapshot](../discovery/) without signing in.

## Pinned Blood

[Blood 0.0.21](https://github.com/anomalyco/blood/releases/tag/v0.0.21) is pinned in [workspace.blood](../workspace.blood) and the [baseline metadata](../parity/data/baselines.json). The [installer](../tools/blood/install.sh) supports Linux x86-64 and arm64 and checks the release SHA-256 before unpacking. It redownloads the release to compare an existing installation and preserves any mismatch. It leaves the user's global toolchain untouched. Use a supported x86-64-v3 CPU on x86. The standard CI job checks the compiler, VM test and lint. For native build experiments also record Clang, linker, target and code-generation flags. Start with Clang 18 on Linux and compare with the pinned compiler's actual requirements.

```bash
bash tools/blood/check.sh
# For interactive work in this shell
bin=$(bash tools/blood/install.sh)
export PATH="$bin:$PATH" BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off
blood --version
blood test --engine vm
```

[The probe](../core/probe/probe_tests.blood) checks one fixed integer expression in a capability-free package. It proves the toolchain can run a test. It does not implement an Ethereum frame, DvP or the REVM comparator. Record the Rust version, REVM commit, Cargo.lock, features, build flags and provider libraries during S02. Do not claim native or arm64 validation from a VM run on x86-64.

## Frame engine

[core/bevm](../core/bevm/frame.blood) runs one frame. It covers every opcode that needs no host. `bash adapters/replay.sh NEW_DIR` builds it and pinned REVM from clean state, checks the S03 traces and opcode tests, and requires 235/235 kit smoke frames from both engines. It needs network access. With two built executables, run the checks alone:

```bash
export BEVM_FRAME=/path/to/bevm-frame REVM_FRAME=/path/to/revm-frame
python3 -B -m unittest discover -s tests
python3 -B adapters/smoke.py "$BEVM_FRAME" "$REVM_FRAME" "$(mktemp -d)"
```

Without those variables the native tests skip, so a green `verify.sh` does not show that the engine works. [EVM replay](evm-replay.md) prepares every dependency and runs the whole frozen Osaka corpus. Through these executables, opcodes that need a host, such as SLOAD and CALL, report `unsupported`. So does memory above 64 MiB. See the [evidence](../evidence/frames/report.md).

The library entry `execute_in` adds state, logs and the environment. See the [host API](host-api.md) and its [evidence](../evidence/state-frames/report.md). Run `blood test` in both engines to check it. For the fixed native harness, run `blood build hosted.cli.main --release -o /path/to/bevm-hosted`, then `BEVM_HOSTED=/path/to/bevm-hosted python3 -B tests/test_vm_hosted.py`.

## Parity

Run the [original kit commands](../parity/README.md) from `parity/`, resolving built adapters against the repository root. Keep `fixtures.tar.gz` and benchmark runs out of Git. Validate manifests and result identities before comparing performance. The [paired benchmark](../parity/docs/Benchmark.md) needs two actual executables. The offline checks do not download or execute Ethereum's full fixture release.

To reproduce the original inventory check use `(cd parity && sha256sum -c SHA256SUMS)`. Keep independent baselines and any authorised updates in separate reviewed revisions. GitHub CI packages only the committed files.
