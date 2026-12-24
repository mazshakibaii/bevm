# Standalone program

`bevm-signed` takes signed Osaka transactions as bytes, with their state and block context, and executes them in one process. It decodes the bytes, recovers the sender and the type 4 authorities, runs the engine and calls established native libraries for the cryptography. It needs no Python, Rust, helper program or network at run time.

It is optional. The library, `bevm-tx` and the [replay](evm-replay.md) work as before, and none of them links the native libraries. Use synthetic data.

## Build

You need Linux x86-64 with an x86-64-v3 CPU, Git, curl, jq, tar, dpkg, GNU binutils, `clang-18`, the C++ headers and static runtime of GCC 13, and libLLVM 20.1 (Ubuntu 24.04 packages `clang-18`, `libstdc++-13-dev` and `libllvm20`). The build downloads Blood 0.0.22 and the pinned library sources, checks their SHA-256 and installs nothing. It uses neither Python nor Rust.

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
| `fork` | `Osaka`. Any other fork is `unsupported` |
| `env` | The block context, as in [example.jsonl](../standalone/example.jsonl) |
| `pre` | The accounts that the transaction can reach, with balance, nonce, code and storage |
| `txbytes` | The signed transaction, `0x` and hex. Legacy or type 1 to 4 |

| Reply `status` | Meaning |
|---|---|
| `accepted` | Executed. `success`, `gasUsed`, `output`, `logs` and the state in `post` follow. A revert is accepted with `success` false |
| `invalid` | Osaka refuses the transaction. `reason` is the EELS exception name |
| `unsupported` | This program cannot tell. See [ADR 0004](adr/0004-unsupported-is-not-a-result.md) |
| `error` | The input is malformed or a library failed. Never an Ethereum result |

**Chain ID.** The default is 1. `--chain-id N` sets another, from 1 to 2^64 - 1. It decides which signatures are valid, what `CHAINID` returns and which type 4 authorizations apply. A transaction signed for another chain is `invalid`. Only the rules of Osaka are implemented, so another chain ID does not add another chain's rules.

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

Versions, digests and licences are in the [dependency list](dependencies.md#in-the-standalone-program).

## Use from Blood

`tx_apply_direct` runs a transaction with the `NativeBackend` in scope and a `Native.direct()`, which [native_direct.blood](../standalone/direct/native_direct.blood) defines together with the linked backend. `NativeBackend` is a Blood service with one function, `answer`, which returns `.None` if the host failed. The layer `NativeBackend.Linked` calls the libraries. `NativeBackend.Absent`, in `core/bevm`, always fails.

**After `TxUnsupported`, check `native.fault`.** If it is true, the backend failed and the result is an error. Otherwise the engine met one of its limits. Neither is an Ethereum result.

Only `main` or a test can open the linked libraries, so follow [signed_cli.blood](../standalone/signed/signed_cli.blood). The other entry points need no backend and behave as before.

## Test

On a clean commit, with the [prepared environment](evm-replay.md) in `$S` and `strace` installed:

```bash
bash tools/release/standalone.sh ../standalone-verified --prepared "$S"
```

It builds the program from an empty store, runs the tests of each library binding, then tests that file with an empty environment under `strace`, which fails the run on a child process, another program or a network call, and scores all 14,664 frozen Osaka state cases with it. Python and Rust serve only the tests. It writes `summary.json` only if everything passed. CI runs it after the [release verification](release.md#ci), which it does not replace.

## Limits

- The program is experimental and nobody has reviewed its security. A flaw in a linked C or C++ library runs inside the process.
- BLS12-381 and KZG use the same libraries as the Rust backend. Agreement between the two says nothing about that arithmetic. The EELS fixtures are the independent check.
- The frozen fixtures use chain ID 1 only. Other chain IDs rest on smaller tests.
- If memory runs out inside evmone, the program ends without a reply. Other library failures give `error`.
- It checks neither blob proofs nor blocks, and prints no state root.
- It reads all input before the first reply, so memory grows with the input.
- The first point evaluation of a process loads the KZG setup, which takes about a second.
- The engine's [memory limits](https://bevm.aorta.network/support) apply and give `unsupported`.
