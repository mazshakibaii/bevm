# eth_modexp

The MODEXP precompile (address 0x05) under Osaka rules, and its result under older ones, in Blood alone. It has no dependencies, FFI or C.

**Nobody has reviewed this code. It is not constant-time: the time depends on every input. Use it for public data only, such as a precompile call, and never with a private key.**

```
let done = eth_modexp.precompile(gas, input)            // .Done { gas_used, output } or .Halted
let old = eth_modexp.unpriced(input, longest)           // The output alone, or .None if a length is over `longest`
let power = eth_modexp.modexp(base, exponent, modulus)  // Big-endian bytes, as long as the modulus
```

`precompile` follows EIP-198, the 1024-byte limit on each length from EIP-7823 and the price from EIP-7883. It halts before any big arithmetic when a length is over the limit or the gas is short. `modexp` has no limit of its own, so a caller with untrusted lengths must check them first.

`unpriced` is for forks before Osaka, which had other prices and no limit on the lengths. BEVM checks the price before it asks for the result.

## How it works

Square and multiply on `std.bigint`, with a division after each product. Odd and even moduli take the same path. Montgomery multiplication would need a second path for even ones.

For a modulus of n words and an exponent of e bits, the division makes each step O(n²), and the whole call is O(e · n²) with up to 2e products. The price grows in the same way. A base longer than the modulus adds one division, which the price of the longer operand covers. Products allocate, so small moduli pay the most overhead for their gas. On one machine it took [0.71 to 5.2 times as long as OpenSSL](../../evidence/pure-precompiles/report.md).

## The exponent's head

The pseudocode in EIP-7883 takes the exponent's low 256 bits (`exponent & (2**256 - 1)`) for its bit count. This code takes the first 32 bytes, as EIP-198 defines and as the execution specification does. The EIP's own price for `modexp_guido_1_even`, 51136, only fits the first 32 bytes. The vectors in the tests have exponents of up to 216 bytes.

## Test

`blood test core/eth_modexp` runs the rules and 64 vectors with results from Python's `pow`. [vectors.py](tests/vectors.py) writes those vectors. It also compares a built program with the 45 vectors that go-ethereum publishes, which you download, and any number of random ones:

```
bash experiments/modexp/build.sh NEW_DIR
python3 -B core/eth_modexp/tests/vectors.py check NEW_DIR/pure modexp_eip7883.json 60000
```

[experiments/modexp](../../experiments/modexp) also builds the same program on OpenSSL. On an idle machine, `python3 -B experiments/modexp/bench.py NEW_DIR/pure NEW_DIR/native` times both.
