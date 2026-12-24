# Is there a compelling case for an EVM in Blood?

**Keep REVM. Blood is productive for small, isolated changes, but the evidence does not justify building a second EVM.** The most promising safety difference from [S04](../S04/report.md) went away with a small Rust API change. Runtime performance is unresolved. The new evidence for Blood is in the speed of editing, checking and building a small interpreter.

Research only · [#17](https://github.com/mazshakibaii/bevm/issues/17) · 24 December 2026 · base `c63947ed13a87a85cc6e44d06cb21c3abcb047a6` · [previous G1 recommendation](../S08/G1.md) still unsigned. Settlement excluded. No production handler changes.

## What changed our assessment

1. **Nested closure.** The [old Rust host](../../experiments/controls/rust/host/src/lib.rs) accepted a forgotten child commit and left slot 10 instead of 42. The [revised host](../../experiments/blood-case/scope/host.rs) makes opening private and requires each child closure to return its own proof, using the existing scoped operation recursively. Both versions are 75 lines. Both Blood and revised Rust rejected forgotten closes at child and grandchild depth and produced the four correct commit and discard states (42, 42, 10, 20). Blood rejected a missing parent value by type mismatch. Rust rejected a missing proof with E0308. Rust also blocked reuse, raw opening and returning another scope's proof. [All 14 Rust checks](../../experiments/blood-case/scope/green.log) include the two old controls. Blood makes linear ownership explicit, Rust still needs API discipline. Neither proves a deliberate rollback targets the right state. No panic or arbitrary-depth proof.
2. **Effects.** [Eight helper variants](../../experiments/blood-case/effect/findings.md) show that the supplied-only native control works and a missing system clock service gets an actionable diagnostic. Two other undeclared clocks compile through a dependency with empty capabilities. Each produced wrong state twice. One VM test even passed, while the VM refused the valid control. A purity check in a precondition rejected both specific helpers with a confusing totality diagnostic. That says little about an entire interpreter. Keep native state oracles and audit dependencies in either language.
3. **Runtime.** The [two S05 attempts](../S05/report.md) failed the REVM self-control. On the local Ubuntu 22.04 AMD EPYC 9645 guest (8 vCPUs, kernel 5.15, compared with Boat Ubuntu 24.04, 4 vCPUs, kernel 7.0 in S05), again CPU 3, 60 samples per loop, the sample standard deviation divided by the mean was 3.018% narrow and 18.254% wide. Both exceeded the prespecified 3% ceiling. Stopped before another A/A or A/B run. No speed conclusion, dedicated host or arm64 result. The raw uncached frame paths also do different code analysis.
4. **Extension rate.** One Boat agent added EQ, AND, OR and XOR to a scratch copy in one edit. [Its log](../../experiments/blood-case/op/observations.log) went from 0/104 to 104/104 in a reported 52 seconds from first read to final checks (agent estimate, 79 seconds for its full session). No failed compile. The host reproduced 104/104 on each engine, then 776/776 on each against [independent Python integers](../../experiments/blood-case/op/cross.py), including one-bit changes, exact and insufficient gas, and stack underflow. The 235-vector kit stayed **156 passed, 79 unsupported** because these handlers do not resolve its gaps. Four simple operations give no estimate for calls, state, gas refunds, journaling or fork transitions.

## Build and agent experience

Wall times and [binary checksums](host.sha256) for the actual unmodified [S03 executables](../S03/report.md). Dependencies were present locally. Two separate output/cache directories per engine, same source path, one host. The first run included three unchanged builds and checks, then an identical edit to the CLI usage message. Check preceded rebuild. No download time, process isolation guarantee or statistical significance.

| Observation | Blood 0.0.21 | Rust 1.97.1 + REVM v120 |
|---|---:|---:|
| Clean release, seconds | 1.88 / 1.79 | 11.16 / 11.50 |
| Unchanged release, median | 6.2 ms | 117.6 ms |
| Warm check, median | 4.7 ms | 115.8 ms |
| Check after edit | 69 ms | 169 ms |
| Build after edit | 0.89 s | 3.11 s |
| Binary, bytes | 334,088 | 541,728 |
| First clean working directory | 81,464 KiB | 152,436 KiB |
| Same-host clean binary hash match | yes | yes |

Blood offers quick feedback here. REVM builds a much larger dependency graph and implements substantially more of the EVM. Cargo's release profile uses thin LTO, with incremental builds disabled. The working directories exclude the installed compilers, prefetched Cargo sources and Blood standard store. Rust's target includes its executable. Blood writes its executable beside the temporary source. The patched binary remained 334,088 bytes with a different digest. File length alone is a poor change detector. [S02](../S02/report.md) and S03 found cross-host differences, including a glibc portability constraint. These are Linux test artifacts.

Three parallel fresh Boat conversations used the same Claude Opus 5.6 low-effort configuration and separate private sandboxes. Prompt wall times from the host logs were approximately 77 s for Rust scope, 109 s for Blood effects and 79 s for Blood opcodes, excluding provisioning. The effects agent corrected one syntax mistake. Its [diagnostics](../../experiments/blood-case/effect/probe.log) also show why a VM refusal alone is ambiguous. These tasks differ. One agent per task cannot establish comparative productivity, code review cost or maintenance effort. No reliable token billing was available. Estimated research effort including setup, failures, parallel sessions, host and review is under 0.10 person-day at eight hours per day, within the 0.25 cap.

## Reproduce

From the repository root on x86-64-v3 Linux, using the [pinned tools](../../docs/build.md), Ubuntu 24.04, Clang 18, LLVM 20.1 and GNU ld 2.42. Use the same Blood release and REVM lock as S03. Have Cargo and Rust 1.97.1 on PATH. The host used a clean container with previously fetched sources, an empty build target and the [build script's flags](../../experiments/blood-case/builds.py).

```bash
set -eu
p=experiments/blood-case
unset BLOOD_CPU BLOOD_STD_STORE BLOOD_DAEMON BLOOD_JOBS
export PATH="$(bash tools/blood/install.sh):$PATH"
bash "$p/scope/run.sh"
python3 "$p/nested.py"
python3 "$p/effect/probe.py"   # --require-safe gives a deliberate failure
tmp=$(mktemp -d)
export CARGO_HOME="$tmp/cargo"
cargo fetch --locked --manifest-path adapters/revm/Cargo.toml
python3 "$p/builds.py" "$tmp/build"
git archive HEAD | tar -x -C "$tmp"
# Scratch patch retained on the research PR only. Fetch its history if needed.
git cat-file -e fe9544cb8c51520e5821f501f63c77b39e8d7c91 || git fetch origin refs/pull/18/head
git show fe9544cb8c51520e5821f501f63c77b39e8d7c91:"$p/op/handlers.patch" > "$tmp/handlers.patch"
(cd "$tmp" && git apply handlers.patch)
. adapters/blood-env.sh
mkdir "$tmp/isolated"
(blood_env "$tmp/isolated" && cd "$tmp" && "$blood" build bevm.cli.main --release -o "$tmp/extended")
python3 "$p/op/check.py" "$tmp/extended"
python3 "$p/op/check.py" "$tmp/build/Rust-1.bin"
python3 "$p/op/cross.py" "$tmp/extended" "$tmp/build/Rust-1.bin"
# Expected exit 1, 156/235 and 79 unsupported. Inspect the printed denominator.
rc=0
python3 parity/tools/parity.py smoke -- "$tmp/extended" >"$tmp/smoke" || rc=$?
test "$rc" = 1
grep 'Smoke: 156/235 passed. Missing 0.' "$tmp/smoke"
test "$(grep -c 'got unsupported' "$tmp/smoke")" = 79
cc -O2 experiments/bench/host_noise.c -o "$tmp/noise"
taskset -c 3 "$tmp/noise"       # run alone, if CPU 3 is available
bash tools/ci/verify.sh
```

[Checksums](host.sha256) cover the private `runs/S17/host/` binaries, scratch patch, compile log and noise samples. The original source patch is pinned to [the research revision](https://github.com/mazshakibaii/bevm/blob/fe9544cb8c51520e5821f501f63c77b39e8d7c91/experiments/blood-case/op/handlers.patch). The offline suite checks the unchanged baseline. Run the native probes separately.

**Revisit only with new evidence.** A repeatable advantage on an equally scoped stateful task, a reliable deterministic boundary and a quiet benchmark host could change this recommendation. The highest-value development comparison would give both agents the same reversible state change with hidden tests and reverse the order. No follow-on work is commissioned here.
