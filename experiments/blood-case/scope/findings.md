# X3 against recursively scoped Rust

Question: does S04's X3 differential survive a stronger, still safe Rust host? **No, for this fixed case.**

[host.rs](host.rs) changes [S04's host](../../controls/rust/host/src/lib.rs) in two places: `open` is private, and `nest` takes the same higher-ranked branded closure as `scope`. No `unsafe`.

| Case | S04 Rust | Here |
|---|---|---|
| Child forgets to close | Builds, slot 10 (rerun) | E0308 |
| Grandchild forgets to close | Not run | E0308 |
| Child reused | Not run nested | E0382 |
| Raw `open` | Allowed | E0624 |
| Another scope's proof returned | Not run | Lifetime error, no code |

Valid slots, worked by hand: commit 42 at both depths, discarded child 10, discarded grandchild 20. Each rejected case has a building twin.

S04 recorded Blood rejecting X3 with `type_mismatch`. Blood was not rerun here and S04 did not test depth 2. So X3 shows a gap in S04's Rust host, not a Blood-only capability. S08's G1 note cites X3 and needs revisiting.

Limits: rustc 1.97.1, one fixed input each, synthetic slot. Not tested: early return, `?` or value-returning bodies, panics, ergonomics. An explicit wrong discard or wrong parent still type checks, so the state oracle stays necessary.

Run `bash experiments/blood-case/scope/run.sh`. [red.log](red.log) is the same check against S04's host (11 failures), [green.log](green.log) the final run.
