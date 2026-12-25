# bevm_pure

Osaka precompiles for BEVM in Blood alone: `0x02` SHA-256, `0x03` RIPEMD-160, `0x04` identity, `0x05` MODEXP and `0x09` BLAKE2 F. Nothing is linked. A call to any other precompile is a host fault, never an Ethereum result. [ADR 0008](../../docs/adr/0008-pure-blood-precompiles.md) says why it is a package of its own.

**Nobody has reviewed this arithmetic, and it is not constant-time. Use it for public data only.**

## Install

Add `bevm` and `bevm_pure` from the same commit. Blood refuses two different ones. `COMMIT` is the full hash of any commit on `main` that has this directory. Older commits, without a `core/bevm_frame` directory, also need `--caps Env,Stdio` on both commands.

```bash
blood pkg add github:mazshakibaii/bevm@COMMIT --path core/bevm
blood pkg add github:mazshakibaii/bevm@COMMIT --path core/bevm_pure
```

Then, in `main` or a test:

```blood
let native = bevm_pure.native()
let receipt = provide { bevm_pure.Pure } { bevm.tx_apply_direct(tx, mut env, mut native, mut state)? }
```

After `TxUnsupported`, `native.fault` is true if the transaction called a precompile that is not here. [example.blood](../bevm_pure_example/example.blood) is a whole program. Run it with `blood run bevm_pure_example.main` from the root of this repository.

The arithmetic works without BEVM. `--path core/eth_hash` installs RIPEMD-160 and BLAKE2 F, and `--path core/eth_modexp` installs [MODEXP](../eth_modexp/README.md). Neither needs `--caps`.
