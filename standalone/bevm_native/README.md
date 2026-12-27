# bevm_native

The precompiles of every fork from Frontier to Amsterdam, and signer recovery for [BEVM](../../README.md), linked from established C and C++ libraries. It is experimental and nobody has reviewed its security. Use synthetic data. [How to add and use it](../../docs/standalone.md#use-from-blood).

## The archive

`native/libbevm_native.a` is a prebuilt binary for x86-64 Linux with glibc 2.38 or later, such as Ubuntu 24.04. It holds one object with the code that BEVM uses from libsecp256k1, OpenSSL's libcrypto, evmone, blst, c-kzg-4844 with its trusted setup, and the GCC C++ runtime, plus the three adapters beside it. Only the nine `bevm_*` functions are visible. It needs no other library.

**Processor.** Your program needs x86-64-v3, which has AVX2 and BMI2. Blood builds for that by default, and the archive's libsecp256k1 needs it too. Built with `BLOOD_CPU=generic` or an older processor's name, the program still builds and starts on an older processor, but it stops with an illegal instruction at the first signature or ECRECOVER. The other libraries in the archive run on any x86-64 processor.

Its SHA-256 is in [SHA256SUMS](native/SHA256SUMS), and [NOTICES.txt](NOTICES.txt) has the licences. If you distribute a program that links this package, include that file. Whoever installs the package trusts this file, and gets a security fix in one of the libraries only through a new commit here. To check it, build it again and compare:

```bash
bash native/build.sh /tmp/rebuilt
cmp native/libbevm_native.a /tmp/rebuilt/libbevm_native.a
```

[build.sh](native/build.sh) downloads each source by a pinned SHA-256. The C++ headers are pinned too. The compiler, the linker and the C headers come from your machine. The committed file was built with `clang-18` 1:18.1.3-1ubuntu1 and binutils 2.42-4ubuntu2.12 on Ubuntu 24.04. Another version may give other bytes.

**To update a library,** change its version and digest in `build.sh`, run `bash native/build.sh native`, write the new digest with `(cd native && sha256sum libbevm_native.a > SHA256SUMS)`, update `NOTICES.txt` and the [dependency list](../../docs/dependencies.md), then run the [tests](../../docs/standalone.md#test).
