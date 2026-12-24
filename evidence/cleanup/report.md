# Checkout cleanup and README quickstart (#58)

24 December 2026 · base 698868e · synthetic data only

**Question.** Can the README lead with a short, real transaction, and can the finished discovery material go, without losing an active check, notice or link?

**Answer.** Yes, within the focused checks below. No engine code, benchmark result or frozen input changed.

## Changes

- The README runs `core/transfer`, a new example that uses the existing `bevm.tx_apply`. Its setup commands run in a subshell.
- `discovery/`, its queue, workflow and helpers, and 11 unused skills are gone. Links point to the original revision.
- `third_party/` is gone. Licences and skill pins are in [.agents](https://github.com/mazshakibaii/bevm/blob/4b25ee5609806e87e1dc7fdc9c6d26082da2b6d0/.agents/README.md), and the inventory is in [docs](../../docs/dependencies.md).
- The queue tests went with the queue. The skill pin check moved to `tests/test_skills.py`.

## Checks

| Check | First result | Final result |
|---|---|---|
| `blood run transfer.main` | Exit 1, no such entry | Exit 0, output equals the README |
| README setup block with a cached Blood | Not run red | Exit 0. With libLLVM missing it returns 2 and the shell stays open |
| Exact wei, printed by a temporary copy | Not run red | Alice 8999979000000000000, Bob 1000000000000000000, gas 21000, success true |
| `python3 -B -m unittest tests.test_ci tests.test_skills` | Failed on scope, a script glob and the missing lock | 11 passed |
| `python3 -B -m unittest tests.test_release_package` | Failed on the old inventory path | 9 passed |
| `python3 -I -B tools/release/crates.py --check` | Not run red | 135 crates match |
| Kit checksums and relative Markdown links | Nine evidence links were broken by the removal | Kit passes, no broken project link |

The expected balances are 10 ETH less 1 ETH less 21,000 gas at 1 gwei, worked by hand. The example's author also ran `blood check`, `blood lint` and a release build, and the four engine binaries kept their recorded hashes. That author's first README runs failed on harness mistakes with `PATH` and a missing file, and passed once corrected.

## Environment, spend and limits

Boat VM with 8 vCPUs, Ubuntu x86-64, Blood 0.0.21, Clang 18 and libLLVM 20.1. The host started it at 10:15 UTC. Charges are unknown.

- The full suite, native verification and corpus replay were not run here. Host CI and review are separate.
- No automated test runs the example or compares it with the README. `blood check` and `blood lint` cover its source.
- The clone command was not run.
- The pinned `code-review` skill still names a removed setup skill. The [skill record](https://github.com/mazshakibaii/bevm/blob/4b25ee5609806e87e1dc7fdc9c6d26082da2b6d0/.agents/README.md) explains it.
- Three example links inside the pinned `domain-modeling` skill have no target, as upstream.
