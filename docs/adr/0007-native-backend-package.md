# ADR 0007 · The native backend is a package with a prebuilt archive

24 December 2026. It adds to [ADR 0005](0005-standalone-links-native-libraries.md). The owner approved the binary on 25 December 2026, see [below](#what-the-owner-decided).

## Context

The linked precompiles existed only inside `bevm-signed`. [workspace.sh](../../standalone/direct/workspace.sh) copied the engine, the bindings and three archives into one temporary package, so nobody else could add the backend with `blood pkg add`. The open question was how five C, C++ and assembly libraries reach a consumer.

## What Blood 0.0.22 allows

Each row is a small package, fetched with `blood pkg add file://… --rev … --path … --allow-ffi` from a local Git repository into an outside project and then built there. To repeat one, take a package with an `extern service`, one C function and the `Link` field shown.

| Tried | Result |
|---|---|
| A layer for a service that another package declares, provided by an outside `main` | Works, with `allow_ffi` on the dependency |
| Sibling workspace packages of a package fetched by `--path` | Resolved from the same commit |
| `c_sources: ["native/a.c"]` | Works |
| `c_sources: ["native/b.cpp"]` | Refused: `external C source must end in lowercase .c or .m` |
| `c_sources: ["native/c.S"]` | Refused with the same message |
| `c_flags: ["-xc++"]` | Refused: `'-xc++' is not allowed in 'c_flags'` |
| `__asm__` inside a `.c` file | Refused, because Blood compiles fetched C with `-fno-gnu-inline-asm` |
| `lib_dirs: ["native"], libs: ["x"]` with `native/libx.a` in the package | Works |
| `libs: ["x"]` without the archive, and the consumer sets `LIBRARY_PATH` | Works. Without the variable, the link fails |
| `lib_dirs` or `-L` with an absolute path | Refused: a path stays inside its package |

## Options

| | (a) Sources that Blood compiles | (b) Prebuilt archive in the package | (c) A setup script that the consumer runs |
|---|---|---|---|
| Works through `blood pkg add` | Not for evmone, which is C++, nor for blst's assembly. libcrypto needs its own configure step and generated assembly | Yes, for everything | Only after a second step, and every later build needs `LIBRARY_PATH` |
| Repository size | Not measured, because it cannot carry all five | 9.2 MB, 3.6 MB compressed, again for each update | Nothing |
| Pinned by digest | `package.lock` covers the sources | `package.lock` covers the archive. `SHA256SUMS` and the build script tie it to its sources | Only the script checks digests. The lock file does not see the library |
| Trust | The upstream projects | Also whoever built the archive, until someone rebuilds it | The upstream projects and the consumer's own compiler |
| Licences | Notices in the sources | Notices must be added, because this distributes binaries | The consumer collects them |

## Decision

**(b).** [standalone/bevm_native](../../standalone/bevm_native/README.md) depends on `bevm` and `eth_tx`, provides the linked `NativeBackend` and recovers signers. `core/bevm` stays pure Blood without FFI.

- **One archive with one object.** It holds only the code that the nine `bevm_*` functions reach and shows no other name, so its OpenSSL, blst and C++ runtime cannot meet another copy in the consumer's program.
- **The binary is checkable.** [build.sh](../../standalone/bevm_native/native/build.sh) builds it from sources pinned by digest. The [release check](../standalone.md#test) builds it again and stops unless the bytes are the same.
- **One copy of the bindings.** `bevm-signed` uses the same package. Its build still compiles the archive from source and never uses the committed file.
- **A fault stays a fault.** Any other address, and any failure inside a library, is `.None`, as in [ADR 0004](0004-unsupported-is-not-a-result.md).

## Consequences

- The package works only on x86-64 Linux with glibc 2.38 or later, such as Ubuntu 24.04, because Ubuntu's OpenSSL was built against that glibc. By its symbol versions, a program with `bevm` alone needs only 2.34. Another platform needs its own archive.
- Since #137 the archive also needs an x86-64-v3 processor, because its libsecp256k1 is [built for one](../../evidence/signer-recovery/report.md). A program built for an older processor, with `BLOOD_CPU=generic` or that processor's name, stops at its first signature with an illegal instruction. That is the exception to "a fault stays a fault": the archive doesn't look at the processor first.
- A security fix in a library reaches consumers only when we rebuild, commit and tag. The [package README](../../standalone/bevm_native/README.md#the-archive) has the steps.
- The rebuild pins the sources and the C++ headers, but not `clang-18`, binutils and the C headers of the machine. An Ubuntu update of one of them can stop the release check until someone commits a new archive.
- The history keeps every version of the archive.

**Installing takes one flag, `--allow-ffi`.** At first it also took two grants, because `core/bevm` and `core/eth_tx` declared `.Env` and `.Stdio` for the small programs inside them, and Blood 0.0.22 asks every consumer to approve what a dependency declares. Those programs are now packages of their own, and `bevm`, `eth_tx` and `bevm_native` declare `caps: []`. The [install test](../../standalone/consumer/test.sh) fails if one of them asks for a capability again.

## What the owner decided

On 25 December 2026 the owner approved:

1. **The binary.** The 9.2 MB archive is committed to this public repository, with the update policy above.
2. **The move.** The two command-line programs leave the libraries, in a separate pull request. It merged on the same day as #77.
3. **OpenSSL as it is.** The archive keeps the two unused parts of OpenSSL that name another project as their origin. Cutting them out would mean replacing private OpenSSL functions.

On 27 December 2026 the owner approved:

4. **The x86-64-v3 processor.** The archive takes the faster build of libsecp256k1, and programs built for older processors lose the package. The choice was between this build, with 4.1% less time than REVM on the mixed block, and one for any x86-64 processor, with 1.1% less.

Still open: a review of the notices by someone with legal training. [What was compared](../dependencies.md#what-was-compared) names the point that needs one.
