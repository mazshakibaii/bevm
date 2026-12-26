# Precompile backend

`native-precompile` runs one precompile per JSON line through `revm-precompile` at the REVM revision the parity kit pins. It has no EVM and no `revm` dependency. The Blood engine does the dispatch, and [bridge.py](bridge.py) connects the two.

```sh
cargo build --release --offline --locked   # needs the pinned git checkout in the Cargo cache
cargo test --offline --locked
```

[EVM replay](../../docs/evm-replay.md) builds it as `$S/pc-target/release/native-precompile`. See [native precompiles](../../docs/precompiles.md) for use with the engine.

## Protocol

Replies come in request order and are flushed one by one.

```json
{"id":"x","address":"0x0000000000000000000000000000000000000004","gas":60,"input":"0x01"}
{"gasUsed":18,"id":"x","output":"0x01","status":"done"}
```

| `status` | Other fields | Meaning |
|---|---|---|
| `done` | `gasUsed`, `output` | Success. A failed ecrecover or P256VERIFY is `done` with output `0x`. |
| `halted` | `reason` | Exceptional halt, out of gas included. The caller loses all the gas. |
| `unsupported` | `reason` | Not a precompile of any fork up to Osaka, or input over 4 MiB. |
| `error` | `reason` | Host fault: fatal error, revert, gas used over gas, or panic. Never an EVM result. |

Prices and limits are Osaka's. Before Osaka the engine charges for `0x01` to `0x08` itself and sends 2^64 - 1 as the gas. With that much, MODEXP has no limit on its lengths, and its `gasUsed` means nothing.

An unreadable line exits 2 after the earlier replies. That covers unknown, missing or repeated fields, an empty id, an address that is not 20 bytes, hex without `0x`, and lines over 8 MiB + 4 KiB.

## Expected values

[tests/cli.rs](tests/cli.rs) has a valid and an edge vector for each of the 18 addresses. Each valid one also runs with one gas less and with spare gas. No expected value was copied from this program.

| Precompile | Source |
|---|---|
| ecrecover | Widely published `a94f5374..` signature vector |
| SHA-256, RIPEMD-160, BLAKE2F | Python `hashlib`, published digests, EIP-152 vector 5 |
| MODEXP | EIP-198 example, Python `pow`, EIP-7883 formula by hand, EIP-7823 bound |
| BN254 and BLS12-381 add, mul, MSM | Affine arithmetic in Python from the generators |
| Pairings | Bilinearity: e(2P,Q)·e(-P,2Q) is 1 and e(P,Q) is not |
| Point evaluation | c-kzg `correct_proof_4_4`, as quoted in REVM's own tests |
| Map to G1 and G2 | RFC 9380 `Q0` times the effective cofactor. The same sum gives the RFC's `P`. |
| P256VERIFY | Signature made with Python `cryptography` |
| Gas | EIP constants: 1108, 2537, 4844, 7883, 7951 and the Yellow Paper |

## Limits

REVM uses this same library, so agreement with REVM says nothing about precompile arithmetic. These vectors are a small sample. The EELS fixtures are the wider independent check. See the [replay result](../../evidence/sprint/report.md).
