# Blood 0.0.21 clock purity

Synthetic probe. `helper` and `frame` both have `caps: []`, and `helper.stamp` declares no `needs`.
The frame must store the supplied time, 1700000000 (worked by hand). Each built binary runs twice.

| Helper | check | lint | VM test | Native test | Native slot |
|---|---|---|---|---|---|
| Supplied time only | pass | pass | refused | pass | right |
| `std.sys.Clock.now()` | `service_wiring` | same refusal | refused | refused | not built |
| `std.perf.now_ns()` | pass | pass | refused | **fails** | **wrong, varies** |
| `std.sync.wait_clock_ns()` | pass | pass | **passes** | refused | **wrong, varies** |
| `now_ns` written in `requires` | unsupported construct | same refusal | refused | refused | not built |
| Contract calls pure `derive` | pass | pass | refused | pass | right |
| Contract calls `derive` using either clock | `totality_violation` | same refusal | refused | refused | not built |

- `needs` and `caps: []` do not establish determinism. The native slot check does find both leaks.
- The VM refuses the valid program too ("host effects require native execution"). Its refusal of
  `now_ns` is therefore not evidence of clock detection. S04 had no valid VM control.
- Lead: `requires derive(time) >= time` makes the compiler reject both clocks inside `derive`.
  It covers only functions the contract calls. The diagnostic is misleading, the clause runs `derive`
  again, and needs-using, failing or looping code is documented as unsupported. Only a one-line helper was
  tested, so this is not a frame-wide guarantee.

Replay from the repository root (needs the pinned toolchain and clang-18):

    python3 -B experiments/blood-case/effect/probe.py                 # exit 0: matches the table
    python3 -B experiments/blood-case/effect/probe.py --require-safe  # exit 1: two clocks accepted

`red.log` is the first failing safety check. Its `contract` case failed on a syntax mistake (braces),
since fixed. `probe.log` is the final run.
