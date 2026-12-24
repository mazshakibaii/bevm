# S04 · Do Blood's safeguards beat idiomatic Rust?

24 December 2026 · [#4](../../discovery/S04.md) · base `bbea60ef3707c7cbbe043ca1f0497e1fbd028150`, which includes prerequisite S02 (`b58e840`, merged in `2316062`) · one Boat worker, Ubuntu 24.04.4 x86-64

**No overall advantage.** Against the strongest Rust design tried here, Blood never rejected a frozen mutant at an earlier stage. Its narrower benefit is that ordinary `blood check` caught cases for which Rust needed a typestate API or a second build target.

**Narrow the Blood guarantee now.** `needs` does not cover every clock. `std.perf.now_ns()` and `std.sync.wait_clock_ns()` compile, lint and run in a frame that declares neither, even with `caps: []`. A frame cannot be called deterministic because its `needs` row omits a clock.

## Results

First stage to object to each mutant. All 23 valid twins built, passed lint and gave the expected slot, so there were no false positives.

| Case | Mutation | Blood | Rust, RAII guard | Rust, typestate scope |
|---|---|---|---|---|
| D1 | Failure path forgets to close | Compiler | None. **Drop rolled back safely, slot correct** | Compiler |
| D2 | Success path forgets to commit | Compiler | Differential. Drop rolled back, so the write was lost | Compiler |
| D3 | Checkpoint thrown away explicitly | Compiler | Lint. If run, 99 stays in the slot | Compiler |
| R1 | Commit, then discard | Compiler | Compiler | Not run |
| C1 | Helper reads the system clock | Compiler | Compiler (`no_std`) | Not run |
| C2 | A dependency starts reading the clock | Compiler | Compiler, **bare target only**. Host build and lint pass | Not run |
| C3 | Helper brings its own clock | Compiler | Compiler, bare target only. Lint also rejects | Not run |
| W1 | Commit the child, discard the parent | **Differential** | **Differential** | Not run |
| W2 | Discard the parent while the child is open | Compiler | Compiler | Not run |
| X1 | Clock that needs no declaration | **Differential** | Compiler (`forbid(unsafe_code)`) | Not run |
| X2 | The same clock inside a dependency | **Differential** | **Differential** | Not run |

[controls.csv](controls.csv) has all 46 rows and [diagnostics/](diagnostics/) has every command, output and exit status. "Differential" means only the comparison with the hand-worked slot found it. X1 and X2 were added after the first results and are exploratory.

- **Wrong parent is a logic error in both languages.** W1 is well typed and leaves 5 where 10 is right. The independent state oracle stays mandatory. W2 is caught because a child owns its parent in Blood and borrows it in Rust.
- **Rust escapes too.** In X2 a `no_std` dependency calls `_rdtsc` in an `unsafe` block and passes the host build, bare target and lint.
- **A Blood VM test can hide the clock.** With `wait_clock_ns` the VM test passed because the VM supplies a virtual clock, while the native program printed a wrong slot. `blood test --engine native` refused that test. With `now_ns` the VM refused and the native test failed correctly. See [vm-probe.log](vm-probe.log). Score native binaries.

## Equivalent safety objectives

| Objective | Blood | Rust |
|---|---|---|
| Close a checkpoint exactly once | `linear struct Checkpoint<P>` | Move-only `Checkpoint`, `Drop` rollback, and `scope`, whose body must return a branded `Closed` |
| Close the child before its parent | Child owns the parent | Child mutably borrows the parent |
| Use only supplied state and time | `Host` service, `needs`, `caps: []` | `Host` trait, `no_std`, bare-target check, `forbid(unsafe_code)`, clippy `disallowed_methods` and `mem_forget` |

The hosts are [host.blood](../../experiments/controls/blood/host/host.blood) (43 lines) and [lib.rs](../../experiments/controls/rust/host/src/lib.rs) (75 lines, both Rust forms, plus a 4-line clippy file). Each [case file](../../experiments/controls/cases/) holds a mutant and its twin, which differ only at lines tagged `//@mutant` or `//@valid`. The `.txt` suffix keeps invalid code out of normal builds.

## How to read the table

- Every program starts at slot 5 and block time 1,700,000,000. [cases.json](../../experiments/controls/cases.json) states each expected slot and why.
- A build failure counts as a rejection only if its diagnostic matches the declared cause. Anything else stops the run as inconclusive.
- `safe_outcome` describes the program if it runs. `yes` means the right slot or nothing built, `rolled_back` means Drop undid a write that should have been kept, `no` means a wrong slot. C2 and C3 in Rust say `no` because the host build still runs, although the bare-target check would block a merge.
- X1 in Rust is stopped by a rustc lint set to `forbid`, during `cargo build`. It counts as compiler.
- After any compile failure `blood lint` and clippy fail for the same reason. That is not a second detection.

## Reproduce

Needs Blood 0.0.21, Clang 18, libLLVM 20.1, Rust 1.97.1 with clippy, and `rustup target add x86_64-unknown-none`. Exact versions are in [environment.txt](environment.txt). Run from the root.

```sh
bin=$(bash tools/blood/install.sh)
export PATH="$bin:$PATH" BLOOD_LIBLLVM=/lib/x86_64-linux-gnu/libLLVM.so.20.1
python3 -B experiments/controls/controls.py run          # all cases, about 10 s on 4 CPUs
bash experiments/controls/vm_probe.sh
python3 -B -m unittest tests/test_controls.py            # offline, checks the committed evidence
bash tools/ci/verify.sh
```

Every job has its own source tree, store, object cache and XDG directories. `HOME` is untouched. Both languages use release builds with overflow checks on. Clock readings change on each run.

## Checks

At `431d6f3e9cb7f403e42a1fc451f7241ecee4d9b8`:

- `bash tools/ci/verify.sh` exited 0, with 73 repository tests (1 skipped), 10 kit tests and 10,000 toy traces.
- From a fresh clone, `tools/blood/check.sh` exited 0, so the new files do not disturb the workspace. The full replay and VM probe matched the committed results apart from clock readings.

The commit that adds this report also corrects the effort column. Its own verify result is in the handoff.

## Failures and changes along the way

- [red.log](red.log) is the first failing check, committed with the case list at `660133c` before any case program existed.
- The first run stopped as inconclusive. rustc reports a bare `return` without the proof as E0069, and only E0308 was declared. E0069 was added. No case or expected slot changed.
- The first Blood host used `std.sync.Cell`, which does not exist. It is `std.cell.Cell`.
- X1, X2 and `caps: []` on the Blood frame followed from seeing clocks without a `needs` row in the `std` listing. All cases were then rerun.

## Untested

| Family | Not covered |
|---|---|
| L01 | Network, randomness, environment, native code through FFI, a sandbox. No search of `std` for every undeclared effect |
| L02 | Panics and traps, `?` paths, storing a checkpoint in a container, `ManuallyDrop` or `Box::leak`, more than one nested level |
| L03 | Everything: missing state read as zero, swallowed host faults, a fault turned into a revert |
| L04 | Leaked logs, double credit, `requires` and `ensures`, property tests, Kani, bounded models |
| L05 | Everything: budgets, allocation, extra loops, timing |
| L06 | Everything: change cost with matched maintainers |

## Limits

- L01 has five mutants, two of them exploratory, L02 has four and L04 has two. Several are variants of one defect. This cannot meet G3 alone.
- One slot, one fixed input per case, one machine, one compiler version each. No Ethereum semantics or performance is tested.
- The same AI worker wrote both sides. No experienced Rust or Blood reviewer has checked that either is the strongest design. `review_minutes` and `reviewer` are blank for that reason.
- The typestate form ran only on the dropped cases. The others do not depend on it by design, which was not tested.

## Spend and assumptions

About 10 minutes of worker time, 0.02 person-days at 8 h/day including setup, against a cap of 1.5. Host review is not included. `engineering_minutes` divides that session evenly over the 46 rows. It is not a per-case or per-language measurement, so it cannot support a claim about which language costs less.

Assumed: the bare-target build and clippy are required checks in the Rust design, and third-party dependencies are not linted.

## Recommendation

1. Do not cite checkpoint safety or declared time as a reason to choose Blood over Rust.
2. If Blood continues, ban `std.perf.now_ns` and `std.sync.wait_clock_ns` by source scan, search `std` for other undeclared effects, and score native runs. Report the gap upstream if the owner agrees.
3. If Rust continues, use the typestate scope and require the bare-target build. Review `unsafe` in dependencies.
4. Keep the independent state oracle in both. G1 and G3 stay with their owners.
