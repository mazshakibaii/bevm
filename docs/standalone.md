# Standalone program

`bevm-signed` takes signed transactions of any fork from Frontier to Amsterdam as bytes, with their state and block context, and executes them in one process. It decodes the bytes, recovers the sender and the type 4 authorities, runs the engine and calls established native libraries for the cryptography. It needs no Python, Rust, helper program or network at run time.

It is optional. The library, `bevm-tx` and the [replay](evm-replay.md) work as before, and none of them links the native libraries. Use synthetic data.

To see what differs for one transaction between two forks, there is [`bevm diff`](fork-diff.md).

## Build

You need Linux x86-64 with an x86-64-v3 CPU, Git, curl, jq, tar, dpkg, GNU binutils, `clang-18` and libLLVM 20.1 (Ubuntu 24.04 packages `clang-18` and `libllvm20`). The build downloads Blood 0.0.24 and the pinned library sources, checks their SHA-256 and installs nothing. It does not use the prebuilt archive of the [package](#use-from-blood). It uses neither Python nor Rust.

```bash
bash standalone/build.sh ./bevm-signed
```

## Run

```bash
./bevm-signed --chain-id 1337 < standalone/example.jsonl
```

The example is signed for chain 1337. Its contract stores and returns `CHAINID`, so the reply has `"output":"0x…0539"`. Without the option the reply is `invalid` with `INVALID_CHAINID`.

Each input line is one transaction with its own state. Each gets one reply line, in the same order.

| Input field | Content |
|---|---|
| `id` | Any string. The reply repeats it. A line without one stops the program with status 2 and no replies |
| `fork` | A fork from `Frontier` to `Amsterdam`, spelled as in the fixtures, so Petersburg is `ConstantinopleFix`. Another name is `unsupported` |
| `env` | The block context, as in [example.jsonl](../standalone/example.jsonl). Each fork needs its own fields and refuses those of later ones |
| `pre` | The accounts that the transaction can reach, with balance, nonce, code and storage |
| `txbytes` | The signed transaction, `0x` and hex. Legacy or type 1 to 4 |

| Reply `status` | Meaning |
|---|---|
| `accepted` | Executed. `success`, `gasUsed`, `output`, `logs` and the state in `post` follow. A revert is accepted with `success` false |
| `invalid` | The fork refuses the transaction. `reason` is the EELS exception name |
| `unsupported` | This program cannot tell. See [ADR 0004](adr/0004-unsupported-is-not-a-result.md) |
| `error` | The input is malformed or a library failed. Never an Ethereum result |

**Chain ID.** The default is 1. `--chain-id N` sets another, from 1 to 2^64 - 1. It decides which signatures are valid, what `CHAINID` returns and which type 4 authorizations apply. A transaction signed for another chain is `invalid`. The rules are those of `fork`, so another chain ID does not add another chain's rules.

**Blob price.** The program works out the price of blob gas from `currentExcessBlobGas`. The update fraction in that formula is the one of the line's `fork`: 3338477 on Cancun, 5007716 on Prague and Osaka, or 11684671 on Amsterdam. `--blob-fraction N` sets another for every line, from 1 to 2^32 - 1. Mainnet has changed it twice since Osaka, so a recent Osaka block needs its own value:

| Mainnet blocks from | `--blob-fraction` |
|---|---|
| Osaka | 5007716, the default |
| 9 December 2025, 14:21:11 UTC ([BPO1](https://eips.ethereum.org/EIPS/eip-8134)) | 8346193 |
| 7 January 2026, 01:01:11 UTC ([BPO2](https://eips.ethereum.org/EIPS/eip-8135)) | 11684671 |

The program does not choose by timestamp. A value that you set applies to every line of a run.

## Precompiles

All 18 Osaka addresses run in the process, without the [restart](precompiles.md) that `bevm-tx --native` needs. Blood checks the input, charges the gas before any expensive work and handles rollback. The libraries do the arithmetic. [ADR 0005](adr/0005-standalone-links-native-libraries.md) says why.

| Address | Precompile | Library |
|---|---|---|
| `0x01` and sender recovery | ECRECOVER | libsecp256k1 |
| `0x02`, `0x03`, `0x05`, `0x100` | SHA-256, RIPEMD-160, MODEXP, P256VERIFY | OpenSSL libcrypto |
| `0x04` | Identity | None |
| `0x06` to `0x08` | BN254 add, multiply, pairing | evmone |
| `0x09` | BLAKE2 F | evmone |
| `0x0a` | KZG point evaluation | c-kzg-4844 and blst |
| `0x0b` to `0x11` | BLS12-381 | blst |

Versions, digests and licences are in the [dependency list](dependencies.md#in-the-standalone-program-and-bevm_native).

## Use from Blood

The package `bevm_native` in [standalone/bevm_native](../standalone/bevm_native/README.md) has the linked precompiles and signer recovery for your own Blood program. It contains a prebuilt archive, so you need x86-64 Linux with glibc 2.38 or later, such as Ubuntu 24.04, Blood 0.0.24 and its linker (Clang 16 or later with `lld`), but none of the library sources or tools above. [ADR 0007](adr/0007-native-backend-package.md) says why it is a binary and who has to trust it. If you distribute a program that links it, include its [NOTICES.txt](../standalone/bevm_native/NOTICES.txt).

**The archive needs an x86-64-v3 processor,** which has AVX2 and BMI2. Blood builds for those by default. If you build for an older one, with `BLOOD_CPU=generic` or that processor's name, your program starts there and then stops with an illegal instruction at its first signature or ECRECOVER. The archive of v0.2.0 doesn't have this limit, but [recovers a signer more slowly](../evidence/signer-recovery/report.md).

If your project already depends on `bevm`, use the same tag or commit for both, because Blood refuses two versions of one package. `--allow-ffi` lets the package call its C functions. It needs no other permission:

```bash
blood pkg add github:mazshakibaii/bevm@v0.2.0 --path standalone/bevm_native --allow-ffi
```

`package.lock` then pins the commit and a hash of every file, the archive included. Your `main` provides the libraries and runs a transaction:

```blood
provide { bevm_native.Linked } {
    let tx = bevm_native.signed_tx(raw, 1)?
    let native = bevm_native.direct()
    let receipt = bevm.tx_apply_direct(tx, mut env, mut native, mut state)?
}
```

| Item | What it does |
|---|---|
| `Linked` | Everything a `main` or a test provides: the C functions and a `bevm.NativeBackend` for all 18 addresses |
| `direct()` | The `bevm.Native` for `tx_apply_direct` |
| `signed_tx(raw, chain_id)` | Decodes the bytes of a signed transaction for that chain and recovers the sender and the type 4 authorities. It refuses bytes of the wrong shape, another chain and a bad signature, and leaves every other rule to the engine. Use the same `chain_id` in `Env` |
| `signed_tx_on(raw, chain_id, fork)` | The same for a block of another fork, which decides the types and signatures that are valid. Give `Env` the same fork. `signed_tx` keeps Osaka's rules |
| `read_tx(raw, chain_id, fork)` | `signed_tx_on` that also returns a transaction that breaks a rule, with that rule's name. `bevm-signed` uses it to name the fault that the specification reaches first |
| `recover_key(digest, compact, parity)` | The 64 byte public key of a signature. `.None` is an invalid signature. Low `s` is your rule |

**After `TxUnsupported`, check `native.fault`.** If it is true, the backend failed and the result is an error. Otherwise the engine met one of its limits. Neither is an Ethereum result, and `NativeFault` from the other two functions is not one either.

Only `main` or a test can open the linked libraries. [consumer/main.blood](../standalone/consumer/main.blood) is a complete program and [signed_cli.blood](../standalone/signed/signed_cli.blood) is the one behind `bevm-signed`. The other entry points of `bevm` need no backend and behave as before. Without `bevm_native`, `bevm` links nothing.

## Test

On a clean commit, with the [prepared environment](evm-replay.md) in `$S` and `strace` installed:

```bash
bash tools/release/standalone.sh ../standalone-verified --prepared "$S"
```

It builds the program from an empty store, runs the tests of each library binding, proves that the pinned sources give the committed archive byte for byte, and installs `bevm_native` from a local Git clone into an [outside project](../standalone/consumer/test.sh). It also builds the [block program](../adapters/block/README.md) and runs every official block test from Paris to Amsterdam with it, and [all of them must pass](../evidence/block-parity/report.md). The tests of Prague run with one thread and the others with four, because the program recovers signers differently then. The tests take 3.6 GB in `$S/blocks`, which the first run makes in about two minutes. It tests the standalone program with an empty environment under `strace`, which fails the run on a child process, another program or a network call, and scores every state case of the 15 forks from Frontier to Amsterdam with it, 83,559 in all. Only 12 of them, those in [unsupported.json](../standalone/tests/unsupported.json), may be `unsupported`, and they must be. Python and Rust serve only the tests. It writes `summary.json` only if everything passed. CI runs it beside the [release verification](release.md#ci), which it does not replace. The downloads stay in `$S/sources` and `$S/vectors` for the next run, like the block tests.

## Limits

- The `bevm_native` package is only for Linux on an x86-64-v3 processor with glibc 2.38 or later, such as Ubuntu 24.04. It contains a prebuilt binary that you have to trust or [rebuild](../standalone/bevm_native/README.md#the-archive). Security fixes in its libraries reach you only through a new commit.
- The program is experimental and nobody has reviewed its security. A flaw in a linked C or C++ library runs inside the process.
- BLS12-381 and KZG use the same libraries as the Rust backend. Agreement between the two says nothing about that arithmetic. The EELS fixtures are the independent check.
- The frozen fixtures use chain ID 1 only. Other chain IDs rest on smaller tests.
- If memory runs out inside evmone, the program ends without a reply. Other library failures give `error`.
- It checks neither blob proofs nor blocks, and prints no state root. To check a block from Blood, use [`run_block`](https://bevm.aorta.network/blocks).
- It reads all input before the first reply, so memory grows with the input.
- The first point evaluation of a process loads the KZG setup, which takes about a second.
- The engine's [memory limits](https://bevm.aorta.network/support) apply and give `unsupported`.
