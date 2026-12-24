# S04 · Do Blood's safeguards beat idiomatic Rust?

24 December 2026 · [#4](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S04.md) · base `bbea60ef3707c7cbbe043ca1f0497e1fbd028150`, which includes prerequisite S02 (`b58e840`, merged in `2316062`) · one Boat worker, Ubuntu 24.04.4 x86-64

**No advantage for G1.** On the nine preregistered cases, Blood never rejected a mutant at an earlier stage than the strongest Rust design tried here. Its narrower benefit is that ordinary `blood check` caught cases for which Rust needed a typestate API or a second build target.

**The match does not extend to nested checkpoints.** In an exploratory case added after review, Blood rejected a forgotten nested commit that the Rust `scope` compiled, rolled back and lost. This is a lead, not a scored result. A Rust API that also scopes the child was not built.

**Narrow the Blood guarantee now.** `needs` does not cover every clock. `std.perf.now_ns()` and `std.sync.wait_clock_ns()` compile, lint and run in a frame that declares neither, even with `caps: []`. A frame cannot be called deterministic because its `needs` row omits a clock.

## Results

First stage to object to each mutant. All 27 valid twins built, passed lint and gave the expected slot, so there were no false positives.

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
| X3 | Nested child forgets to commit | Compiler | Not run | **Differential**. Drop rolled back, so the write was lost |

D, R, C and W are preregistered. **X1, X2 and X3 are exploratory** and do not count towards the G1 answer.

[controls.csv](controls.csv) has the first 50 rows and [diagnostics/](diagnostics/) has every command, output and exit status. X3 was run on its own later and has its own [table](nested/controls.csv) and [diagnostics](nested/diagnostics/). "Differential" means only the comparison with the hand-worked slot found it.

- **Wrong parent is a logic error in both languages.** W1 is well typed and leaves 5 where 10 is right. The independent state oracle stays mandatory. W2 is caught because a child owns its parent in Blood and borrows it in Rust.
- **`scope` guards one level.** Its closure must close the checkpoint it was given, but `nest` returns a plain RAII guard. In X3 the slot ends at 10 instead of 42. Blood reports `type_mismatch`, because the parent comes back only from closing the child.
- **Rust escapes too.** In X2 a `no_std` dependency calls `_rdtsc` in an `unsafe` block and passes the host build, bare target and lint.
- **A Blood VM test can hide the clock.** With `wait_clock_ns` the VM test passed because the VM supplies a virtual clock, while the native program printed a wrong slot. `blood test --engine native` refused that test. With `now_ns` the VM refused and the native test failed correctly. See [vm-probe.log](vm-probe.log). Score native binaries.

## Equivalent safety objectives

| Objective | Blood | Rust |
|---|---|---|
| Close a checkpoint exactly once | `linear struct Checkpoint<P>`, at every level | Move-only `Checkpoint` and `Drop` rollback. `scope` also requires a branded `Closed`, **for the outer checkpoint only**. Not equivalent for nested ones |
| Close the child before its parent | Child owns the parent | Child mutably borrows the parent |
| Use only supplied state and time | `Host` service, `needs`, `caps: []` | `Host` trait, `no_std`, bare-target check, `forbid(unsafe_code)`, clippy `disallowed_methods` and `mem_forget` |

The hosts are [host.blood](../../experiments/controls/blood/host/host.blood) (43 lines) and [lib.rs](../../experiments/controls/rust/host/src/lib.rs) (75 lines, both Rust forms, plus a 4-line clippy file). Each [case file](../../experiments/controls/cases/) holds a mutant and its twin, which differ only at lines tagged `//@mutant` or `//@valid`. The `.txt` suffix keeps invalid code out of normal builds.

## How to read the table

- Every program starts at slot 5 and block time 1,700,000,000. [cases.json](../../experiments/controls/cases.json) states each expected slot and why.
- A build failure counts as a rejection only with the compiler's normal refusal status and the declared cause. A missing target, linker or stage, a crash, an unknown exit status or unreadable output is inconclusive and produces no table.
- A runtime trap counts only with exit 101 and a recognised trap message. No case trapped. The slot after a trap would be `not_observed`, never safe.
- `safe_outcome` describes the program if it runs. `yes` means the right slot or nothing built, `rolled_back` means Drop undid a write that should have been kept, `no` means a wrong slot. C2 and C3 in Rust say `no` because the host build still runs, although the bare-target check would block a merge.
- X1 in Rust is stopped by a rustc lint set to `forbid`, during `cargo build`. It counts as compiler.
- After any compile failure `blood lint` and clippy fail for the same reason. That is not a second detection.

## Reproduce

Needs Blood 0.0.21, Clang 18, Rust 1.97.1 with clippy, and `rustup target add x86_64-unknown-none`. Versions, linkers, CPU targets and flags are in [environment.txt](environment.txt). Run from the root.

```sh
bin=$(bash tools/blood/install.sh)
export PATH="$bin:$PATH"
python3 -B experiments/controls/controls.py run /tmp/s04-all       # all 54 programs, about 10 s on 4 CPUs
python3 -B experiments/controls/controls.py run /tmp/s04-x3 X3     # one case
bash experiments/controls/vm_probe.sh
python3 -B -m unittest tests/test_controls.py            # offline, checks the committed evidence
bash tools/ci/verify.sh
```

A run writes only to a new or empty directory, so a replay cannot mix with committed evidence. `controls.py report DIR` rebuilds a table from recorded stages without compiling. Every job has its own source tree, store, object cache and XDG directories. `HOME` is untouched. Both languages use release builds with overflow checks on. Clock readings change on each run.

## Checks

From a fresh clone at `59238d9aaeb5b215408e9e8a97541916f67b5d27`:

- `bash tools/ci/verify.sh` exited 0, with 83 repository tests (1 skipped, the DvP live replay), 10 kit tests and 10,000 toy traces.
- `bash tools/blood/check.sh` exited 0, so the new files do not disturb the workspace.
- A full replay matched all 54 committed rows and the VM probe matched its log, apart from clock readings. Conflicting `RUSTFLAGS` and `BLOOD_CPU` values were set on purpose and ignored.
- A one-case replay into `evidence/S04` and into a finished replay was refused both times. A stand-in `rustc` reporting no bare target stopped the run as inconclusive before anything was written.

The original stage results, diagnostics, VM log and first red log are unchanged since `f289715`. The commit that adds this section changes only this report. Its own verify result is in the handoff.

## Failures and changes along the way

- [red.log](red.log) is the first failing check, committed with the case list at `660133c` before any case program existed.
- The first run stopped as inconclusive. rustc reports a bare `return` without the proof as E0069, and only E0308 was declared. E0069 was added. No case or expected slot changed.
- The first Blood host used `std.sync.Cell`, which does not exist. It is `std.cell.Cell`.
- Host review found that a missing bare target could pass as a clock detection, a crashed program could earn credit for automatic rollback, and a partial replay could mix with committed results. The [failing checks](red-review.log) came first, at `be26a90`, with X3 and its accepted diagnostics declared there before it was built. Rescoring the recorded stages under the stricter rules changed no observation or classification.
- **Correction.** The runner used to demand libLLVM 20.1 as the code generator. A system call trace shows that setting `BLOOD_CC=clang-18` makes Clang 18 generate the code instead. All S04 native results come from Clang 18. S02's worker build left `BLOOD_CC` unset and its host repeat set it, which may explain their different hashes. That was not tested.
- X1, X2 and `caps: []` on the Blood frame followed from seeing clocks without a `needs` row in the `std` listing. All cases were then rerun.

## Untested

| Family | Not covered |
|---|---|
| L01 | Network, randomness, environment, native code through FFI, a sandbox. No search of `std` for every undeclared effect |
| L02 | Panics and traps, `?` paths, storing a checkpoint in a container, `ManuallyDrop` or `Box::leak`, a Rust `scope` for nested checkpoints, deeper nesting |
| L03 | Everything: missing state read as zero, swallowed host faults, a fault turned into a revert |
| L04 | Leaked logs, double credit, `requires` and `ensures`, property tests, Kani, bounded models |
| L05 | Everything: budgets, allocation, extra loops, timing |
| L06 | Everything: change cost with matched maintainers |

## Limits

- L01 has five mutants, two of them exploratory, L02 has five, one of them exploratory, and L04 has two. Several are variants of one defect. This cannot meet G3 alone.
- One slot, one fixed input per case, one machine, one compiler version each. No Ethereum semantics or performance is tested.
- The same AI worker wrote both sides. No experienced Rust or Blood reviewer has checked that either is the strongest design. `review_minutes` and `reviewer` are blank for that reason.
- The typestate form ran only on the dropped cases and X3.

## Spend and assumptions

Cumulative worker time is about 20 minutes, 0.04 person-days at 8 h/day, against a cap of 1.5. That is about 10 minutes for the first session including setup and 10 for the review fixes. Both are rounded up from the clock. Host review is not included.

`engineering_minutes` divides the cumulative total evenly over all 54 rows, 0.37 each. It is an allocation, not a per-case or per-language measurement, so it cannot support a claim about which language costs less.

Assumed: the bare-target build and clippy are required checks in the Rust design, and third-party dependencies are not linted.

## Recommendation

1. Do not cite checkpoint safety or declared time as a reason to choose Blood over Rust. For nested checkpoints, first compare against a Rust API that scopes the child too.
2. If Blood continues, ban `std.perf.now_ns` and `std.sync.wait_clock_ns` by source scan, search `std` for other undeclared effects, and score native runs. Report the gap upstream if the owner agrees.
3. If Rust continues, use the typestate scope, extend it to nested checkpoints, and require the bare-target build. Review `unsafe` in dependencies.
4. Keep the independent state oracle in both. G1 and G3 stay with their owners.
