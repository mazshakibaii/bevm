# Dependencies and licences

This list supports the owner's licence decision. It is not legal advice and grants nothing. BEVM's own code has no licence, and no notice bundle has been assembled for the binaries. Settle both before any external redistribution.

Licences below are the ones each project declares in its package metadata. Nobody has reviewed the licence texts against them.

## In the packed binaries

| Component | Where | Declared licence | Notice status |
|---|---|---|---|
| Blood 0.0.21 runtime and standard library | `bevm-frame`, `bevm-tx`, `eth-trie`, `eth-tx` | MIT, from the [bundled copy](../.agents/licenses/blood.txt) | The text is in the source. The notices of anything the Blood release bundles were not inspected |
| Rust 1.97.1 standard library | `native-precompile` | Not inspected here | Not collected |
| 107 crates, including `revm-precompile` from REVM v120 | `native-precompile` | Per crate in [native-precompile.tsv](native-precompile.tsv) | Not collected. Nine crates ship no notice file |

The Blood programs load only glibc at run time. `native-precompile` also loads `libgcc_s.so.1`. The package contains neither library.

[native-precompile.tsv](native-precompile.tsv) lists 135 crates for x86-64 Linux, of which 28 are used only while building. "Linked" means that Cargo passes the crate to the program. The linker may still drop its code. Most crates declare MIT, Apache-2.0 or a choice of the two. The others among the linked crates are BSD-2-Clause, BSD-3-Clause, CC0-1.0, Zlib and one choice of Unlicense or MIT.

These nine linked crates ship no notice file, so their texts must come from their projects. They are `alloy-eip2930`, `alloy-eip7702`, `alloy-eip7928`, `alloy-primitives`, `alloy-rlp`, `aurora-engine-modexp`, `blst`, `c-kzg` and `ruint`.

An earlier guide named `fastrlp` under MPL-2.0. That came from metadata for the whole lock file. Cargo does not build it for this program, so it is not in the list.

With the prepared environment sourced, `python3 -I -B tools/release/crates.py --check` compares the list with the locked crates.

## Used to build or test, not in the binaries

| Component | Pin | Declared licence |
|---|---|---|
| Blood 0.0.21 compiler | SHA-256 in [install.sh](../tools/blood/install.sh) | MIT |
| Clang 18, libLLVM 20.1, GNU binutils | Ubuntu packages. The digest of libLLVM is in [engine.sha256](../evidence/release-readiness/engine.sha256) | Not inspected here |
| REVM reference programs | v120 at `6b2e655b` and the Cargo lock files | Their crates are not listed here |
| EELS fixtures `tests@v21.0.3` | Size and SHA-256 in [release.json](../parity/data/release.json) | Not inspected here. The archive is not in the repository |
| uv 0.12.0 on GitHub-hosted runners | SHA-256 in [uv.txt](../tools/ci/uv.txt) | Not inspected here |

### Python wheels

[txenv.txt](../tools/evm/txenv.txt) and [stateenv.txt](../tools/evm/stateenv.txt) pin every wheel by SHA-256. The package contains no wheel.

| Declared licence | Packages |
|---|---|
| MIT | `annotated-types`, `eth-hash`, `eth-keys`, `eth-typing`, `eth-utils`, `hexbytes`, `lru-dict`, `pydantic`, `pydantic-core`, `rlp`, `trie`, `typing-inspection` |
| BSD-3-Clause | `cytoolz`, `toolz` |
| BSD and public domain | `pycryptodome` |
| Apache-2.0 | `sortedcontainers` |
| PSF-2.0 | `typing-extensions` |

## Copied into the source

The [bundled agent skills](../.agents/README.md) from Matt Pocock and Blood carry MIT licences, which do not cover BEVM. This list does not cover other material in `parity/`, `experiments/` and `evidence/`.
