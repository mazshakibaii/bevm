# Dependencies and licences

BEVM's own code is licensed under the [MIT License](../LICENSE). Third-party components retain their own licences. The notice bundle for the packed binaries has yet to be assembled.

Licences below are the ones each project declares in its package metadata. Only for [bevm_native](#in-the-standalone-program-and-bevm_native) were they compared with the licence texts.

## In the packed binaries

| Component | Where | Declared licence | Notice status |
|---|---|---|---|
| Blood 0.0.24 runtime and standard library | `bevm-frame`, `bevm-tx`, `eth-trie`, `eth-tx` | MIT, from the [bundled copy](../licenses/blood.txt) | The text is in the source. The notices of anything the Blood release bundles were not inspected |
| Rust 1.97.1 standard library | `native-precompile` | Not inspected here | Not collected |
| 107 crates, including `revm-precompile` from REVM v120 | `native-precompile` | Per crate in [native-precompile.tsv](native-precompile.tsv) | Not collected. Nine crates ship no notice file |

The Blood programs load only glibc at run time. `native-precompile` also loads `libgcc_s.so.1`. The package contains neither library.

[native-precompile.tsv](native-precompile.tsv) lists 135 crates for x86-64 Linux, of which 28 are used only while building. "Linked" means that Cargo passes the crate to the program. The linker may still drop its code. Most crates declare MIT, Apache-2.0 or a choice of the two. The others among the linked crates are BSD-2-Clause, BSD-3-Clause, CC0-1.0, Zlib and one choice of Unlicense or MIT.

These nine linked crates ship no notice file, so their texts must come from their projects. They are `alloy-eip2930`, `alloy-eip7702`, `alloy-eip7928`, `alloy-primitives`, `alloy-rlp`, `aurora-engine-modexp`, `blst`, `c-kzg` and `ruint`.

An earlier guide named `fastrlp` under MPL-2.0. That came from metadata for the whole lock file. Cargo does not build it for this program, so it is not in the list.

With the prepared environment sourced, `python3 -I -B tools/release/crates.py --check` compares the list with the locked crates.

## In the standalone program and `bevm_native`

The optional [standalone program](standalone.md) is not in the package of binaries. Its build downloads these pinned sources and links them. The [bevm_native](../standalone/bevm_native/README.md) package holds the same code as a prebuilt archive in this repository, `libbevm_native.a`, with its [digest](../standalone/bevm_native/native/SHA256SUMS). Except for Blood, the digest of each source is in [build.sh](../standalone/bevm_native/native/build.sh), which rebuilds the archive.

| Component | Used for | Pin | Declared licence |
|---|---|---|---|
| Blood 0.0.24 runtime and standard library | Everything | [install.sh](../tools/blood/install.sh) | MIT |
| libsecp256k1 0.4.1 | Key recovery | Commit `1ad5185c`, which is tag `v0.4.1`. Built for x86-64-v3 | MIT |
| OpenSSL 3.0.13 libcrypto | Hashes, MODEXP, P-256 | Ubuntu package `3.0.13-0ubuntu3.18` | Apache-2.0 |
| evmone 0.26.0, precompile sources only | BLAKE2 F, BN254 | Commit `ec946179` | Apache-2.0 |
| intx 0.16.0, headers | BN254 | Tag `v0.16.0` | Apache-2.0 |
| blst 0.3.17 | BLS12-381, KZG | Crate archive. Only its C and assembly are built | Apache-2.0 |
| c-kzg-4844 2.1.8 and its trusted setup | KZG | Crate archive. Only its C is built | Apache-2.0 |
| GCC 13.3.0 C++ runtime and headers | evmone | Ubuntu packages `13.3.0-6ubuntu2~24.04.2` | GPL-3.0 with the GCC Runtime Library Exception |

**The repository distributes this code in binary form,** so the notices travel with it in [NOTICES.txt](../standalone/bevm_native/NOTICES.txt). They were [compared with the pinned sources](#what-was-compared) and nobody with legal training has reviewed them. Anyone who distributes a program that links the archive must include them too.

The tests also use the Python and Rust components below, `strace` and nothing else.

### What was compared

On 25 December 2026, and again for libsecp256k1 on 27 December, for the archive with the digest above:

- **What is inside.** A rebuild with a linker map gave the same bytes. The map lists 13 objects that the script compiles, 3 of them from libsecp256k1, and 750 members of the Ubuntu libraries that leave code or data in it: 726 from libcrypto, 22 from libstdc++ and 2 from libgcc_eh. The compiler's dependency lists name the headers.
- **The source of libsecp256k1.** The project publishes no digest of its source archives, but it signs its tags. The tag `v0.4.1` has a good signature by the key `36C7 1A37 C9D9 88BD E825 08D9 B1A7 0E4F 8DCD 0366`, which the project's `SECURITY.md` lists for Jonas Nick, and it names the pinned commit. The files of the pinned archive give the same Git tree as that commit, `c5287e48`. The key came from keys.openpgp.org. Nothing outside the project confirmed that it belongs to that person.
- **Licence texts.** The files of evmone, intx, blst and c-kzg-4844 at the pinned commits equal the Apache-2.0 text in the notices. OpenSSL's leaves out the appendix and has one `https` address. The texts for libsecp256k1 and the GCC exception equal the ones in their sources. None of the Apache-2.0 projects has a `NOTICE` file.
- **Notices inside files.** The sources were searched for other notices: for OpenSSL the files behind each member, matched by name, and the headers they include, with Ubuntu's patches applied. For GCC, the file behind each member and the main internal headers. For the rest, every file that the compiler read. blst's assembly files carry no notice, but the scripts that generate them do. The result is eight notices in OpenSSL and the Hewlett-Packard and Silicon Graphics notice in the C++ headers.
- **What is kept out.** GCC's demangler has licence terms of its own. libstdc++ uses it to print the type of an uncaught exception. [curves.cpp](../standalone/bevm_native/native/curves.cpp) replaces that function with one that only ends the process, and the build stops if the demangler comes back.
- **The trusted setup.** `src/trusted_setup.txt` in the pinned c-kzg-4844 crate has SHA-256 `d39b9f2d047cc9dca2de58f264b6a09448ccd34db967881a6713eacacf0f26b7`. The file `presets/mainnet/trusted_setups/trusted_setup_4096.json` of [ethereum/consensus-specs](https://github.com/ethereum/consensus-specs) at commit `3a25c7cafbea4f9a574a1b4b5e97e5f6289ecd33`, converted with `scripts/convert_trusted_setup.py` of c-kzg-4844, gives the same bytes. The `LICENSE` of that repository is CC0 1.0, and the one of c-kzg-4844 is Apache-2.0. Neither names the setup file itself.

One point needs a legal opinion:

- **Two parts of OpenSSL** name another project as their origin: AES-GCM for AVX-512 (Intel's Multi-Buffer Crypto library) and SM2, SM3 and SM4 (Ribose's code from Botan). OpenSSL has both under Apache-2.0 with the copyright of Intel and Ribose. The notices of the original projects are not included.

## Used to build or test, not in the binaries

| Component | Pin | Declared licence |
|---|---|---|
| Blood 0.0.24 compiler | SHA-256 in [install.sh](../tools/blood/install.sh) | MIT |
| Blood 0.0.24 agent skill, copied unchanged | [.claude/skills/blood](../.claude/skills/blood/SKILL.md), from the same release | [MIT](../.claude/skills/blood/LICENSE) |
| Husky 9.1.7 and commitlint 21.3.0, which check commit messages | [bun.lock](../bun.lock) | MIT. Their own dependencies, listed only there, also use ISC, BSD-3-Clause and Python-2.0 |
| Clang 18, libLLVM 20.1, GNU binutils. Clang also builds the C and C++ of the standalone program | Ubuntu packages. The digest of libLLVM is in [engine.sha256](../evidence/release-readiness/engine.sha256) | Not inspected here |
| REVM reference programs | v120 at `6b2e655b` and the Cargo lock files | Their crates are not listed here |
| EELS fixtures `tests@v21.0.3` | Size and SHA-256 in [release.json](../parity/data/release.json) | Not inspected here. The archive is not in the repository |
| go-ethereum v1.17.12, one file of MODEXP test vectors | SHA-256 in [vectors.py](../core/eth_modexp/tests/vectors.py) | Not inspected here. An optional check downloads it. It is not in the source tree |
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

## Not covered

This list does not cover other material in `parity/`, `experiments/` and `evidence/`.
