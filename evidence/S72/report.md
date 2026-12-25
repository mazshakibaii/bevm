# Standalone Osaka program (#72)

24 December 2026 · base `7e4c839` · tested commit `07c267a`

**Question.** Can one Blood executable take signed Osaka transactions as bytes, recover the signers, run all 18 precompiles in the process and match the frozen EELS fixtures without Python, Rust or another program at run time?

**Answer.** Yes, on one Boat VM. It passed **14,664 of 14,664** frozen Osaka state cases: 13,849 accepted and 815 rejected for the expected reason. None was unsupported. GitHub Actions had not run when this was written.

## Standalone program

`bash tools/release/standalone.sh NEW_DIR --prepared "$S"` passed in 72 s on a clean clone of `07c267a`. These counts are separate from the release verification below.

| Check | Expected values | Result |
|---|---|---|
| Osaka `state_test` corpus, signed bytes in, full reply and state root compared | EELS fixtures | 14,664 of 14,664 |
| Command line: chains 1, 1337 and 2^64 - 1, wrong chain, rejection order, type 4 tuples, 94 decoding fixtures, direct and nested precompiles, rollback, bad input | EELS fixtures, EIPs, worked values, pinned REVM | 30 tests |
| Crypto group, in calls | go-ethereum vectors, Python integers, published digests | 5,166 |
| BN254 group: 359 EELS cases and 6 Blood tests | EELS fixtures, EIP-1108 | 365 |
| BLS12-381 and KZG group, in calls | go-ethereum vectors, EIPs | 4,526 |
| Blood tests of the joined package, with `blood check` and lint of its files | Specification values | 391 |
| Planted faults: gas, state, unsupported, crash | Each must fail its case | 4 of 4 caught |

**No helper at run time.** All 233 corpus and control runs had an empty environment and ran under `strace` as a normal user. Each was one program, with no child process and no network call. This shows that none is used, on a machine that has them. Separately, the example ran once in a root that held only the program, glibc and its loader, in an empty network namespace. It gave the expected gas (43,119) and chain ID (1337). That run is not part of CI.

The program is 7,181,824 bytes, loads only glibc (2.38 or later) and has SHA-256 `d167d4e24f3e82629a62421bdd7e9565dc7c7631f005ec027858e74b11064c58`. CI does not compare this digest. `full.jsonl` equals that of the release replay, `33667809...`.

## Release verification

`bash tools/release/verify.sh NEW_DIR --prepared "$S"` passed in 119 s on the same commit. Its totals are the old ones, plus new tests.

| Check | Result |
|---|---|
| Osaka replay through Python and Rust | 14,664 of 14,664 |
| Decoding, sample, frames against REVM | 94 of 94, 20 of 20, 235 of 235 |
| Blood tests in the VM engine, native and native `--release` | 379 each |
| Cargo and Python tests | 15 passed. 298 of 305 passed and the 7 known optional ones did not run |

[engine.sha256](https://github.com/mazshakibaii/bevm/blob/4b25ee5609806e87e1dc7fdc9c6d26082da2b6d0/evidence/release-readiness/engine.sha256) was the unedited file of this run. The [Blood 0.0.22 run](../toolchain-0.0.22/report.md) replaced it, and later changes to the binaries replace it again.

| Program | Digest | Why |
|---|---|---|
| `bevm-frame` | Unchanged | |
| `bevm-tx` | Changed | The precompile path in `core/bevm` |
| `eth-tx` | Changed | `decode_on` takes the chain ID |
| `eth-trie` | Changed, source identical | See below |

**`eth-trie` moved without a change to its source.** Its package does not depend on `bevm` or `eth_tx`. Fresh builds from the whole workspace gave the recorded digest at the base (`490e0200...`) and the new one here (`7af0a80b...`), the same in the verified runs of `57efbc7` and `07c267a`. With only `core/eth_trie` in the workspace, both revisions gave the same bytes (`10910011...`). So the digest depends on the other packages in the workspace. Which part of Blood 0.0.21 causes that is not known. Expect it to move again when `core/` changes.

## Environment

| Item | Value |
|---|---|
| Machine | Boat VM, 8 virtual CPUs, Linux 7.0.0-44-generic x86_64 |
| Tools | Blood 0.0.21 (`ecd70744`), Ubuntu clang 18.1.3, GNU ld 2.42, libLLVM 20.1 (`4b93481b...`), rustc 1.97.1 and Python 3.12.3 for tests only |
| Linked libraries | Versions and pins in the [dependency list](../../docs/dependencies.md#in-the-standalone-program) |
| Raw output | Boat VM `bx_2263cb86:~/iv/{sa,v}-07c267a`, not in Git. `summary.json` SHA-256 `4080ae1a7e8d75df319dd25b89f5b0069ab8e3478a7281be22c82bf9732a4e32` and `feb968617a0b0500be5f90bcb66488201a1d34a57e10e49d66028a4685fd6a09` |
| Spend | About 25 minutes of one shared VM, from 14:16 UTC. Charges unknown |

## Failures and corrections

- The base has no `standalone/` directory and fixes chain 1 in the decoder. The new CI tests failed before the checker existed.
- Blood 0.0.21 refuses to call an `@export` function from Blood, so the first design for the native calls did not build. The engine now asks the `NativeBackend` service, which `main` provides.
- OpenSSL reports an error, not "invalid", for a P-256 signature whose point is infinity. 20 Wycheproof vectors found it.
- Review found that blst was built with the host's `cc`, that a missing joined test would not have failed the check, and that no test took a library fault through a reply. All three are fixed.

## Limits

- The fixtures use chain 1 only. Other chains rest on worked values, with no second engine.
- blst and c-kzg are also behind the Rust backend and REVM, so only EELS and the published vectors are independent for them.
- A library fault was provoked in Blood tests, not in the built program. Memory exhaustion was not tested. Inside evmone it ends the process without a reply.
- One x86-64 machine. No security review, no committed sanitizer or fuzz run, no timing claim. The licence notices for distributing the program are not collected.

**Next decision.** Whether to distribute the program, which first needs its licence notices and a security review.
