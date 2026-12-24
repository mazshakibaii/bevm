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

[The probe](../core/probe/probe_tests.blood) checks one fixed integer expression in a capability-free package. It proves the toolchain can run a test. It does not implement an Ethereum frame, DvP or the REVM comparator. Use `core/bevm/` for S03. Record the Rust version, REVM commit, Cargo.lock, features, build flags and provider libraries during S02. Do not claim native or arm64 validation from a VM run on x86-64.

## Parity

Run the [original kit commands](../parity/README.md) from `parity/`, resolving built adapters against the repository root. Keep `fixtures.tar.gz` and benchmark runs out of Git. Validate manifests and result identities before comparing performance. The [paired benchmark](../parity/docs/Benchmark.md) needs two actual executables. The offline checks do not download or execute Ethereum's full fixture release.

To reproduce the original inventory check use `(cd parity && sha256sum -c SHA256SUMS)`. Keep independent baselines and any authorised updates in separate reviewed revisions. GitHub CI packages only the committed files.
