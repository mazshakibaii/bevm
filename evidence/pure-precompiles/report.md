# Precompiles in Blood against the linked libraries

24 December 2026 · code and scripts `135671a`

How much slower is a precompile written in Blood than the native library that the standalone program links? **On one cloud VM, SHA-256 and BLAKE2 F took 1% to 21% less time than native, RIPEMD-160 took 36% to 42% more, and MODEXP ranged from 29% less to 5.2 times as long.** Every control was clean, on the first run under this rule. Earlier runs came before it, as the [limits](#limits) say.

Below 1 means that Blood took less time.

| Case | Blood | Native | Blood / native | 95% interval | Native against itself |
|---|---:|---:|---:|---:|---:|
| `sha256-32` | 77 ns | 86 ns | **0.90** | 0.894–0.912 | 0.992–1.003 |
| `ripemd160-32` | 332 ns | 235 ns | **1.41** | 1.410–1.416 | 0.998–1.003 |
| `identity-32` | 27 ns | 27 ns | **0.99** | 0.979–0.995 | 0.995–1.009 |
| `sha256-128` | 119 ns | 150 ns | **0.79** | 0.791–0.796 | 0.996–1.001 |
| `ripemd160-128` | 889 ns | 626 ns | **1.42** | 1.415–1.425 | 0.999–1.001 |
| `identity-128` | 29 ns | 29 ns | **1.00** | 0.986–1.005 | 0.991–1.001 |
| `sha256-4096` | 2.25 µs | 2.28 µs | **0.99** | 0.985–0.988 | 0.999–1.000 |
| `ripemd160-4096` | 17.21 µs | 12.66 µs | **1.36** | 1.358–1.363 | 1.000–1.001 |
| `identity-4096` | 88 ns | 88 ns | **1.00** | 0.990–1.002 | 0.999–1.006 |
| `blake2f-12` | 190 ns | 208 ns | **0.91** | 0.913–0.917 | 0.998–1.002 |
| `blake2f-1024` | 12.68 µs | 12.91 µs | **0.98** | 0.981–0.984 | 0.999–1.004 |
| `modexp-32-odd-65537` | 2.96 µs | 4.19 µs | **0.71** | 0.704–0.709 | 0.998–1.001 |
| `modexp-32-odd-256bit` | 66.19 µs | 12.69 µs | **5.21** | 5.187–5.221 | 0.997–1.001 |
| `modexp-32-even-65537` | 2.95 µs | 3.86 µs | **0.77** | 0.763–0.767 | 0.997–1.001 |
| `modexp-32-even-256bit` | 66.06 µs | 48.10 µs | **1.37** | 1.370–1.380 | 0.999–1.003 |
| `modexp-256-odd-65537` | 37.10 µs | 20.62 µs | **1.80** | 1.794–1.800 | 0.998–1.000 |
| `modexp-256-odd-256bit` | 1,079.64 µs | 234.17 µs | **4.61** | 4.601–4.623 | 0.999–1.002 |
| `modexp-256-even-65537` | 37.50 µs | 40.36 µs | **0.93** | 0.929–0.931 | 0.998–1.002 |
| `modexp-256-even-256bit` | 1,081.72 µs | 687.25 µs | **1.58** | 1.572–1.581 | 0.996–1.001 |

The number in a hash case is the input size in bytes, and in a BLAKE2 F case the rounds. A MODEXP case names the size of base and modulus in bytes, the parity of the modulus, and the exponent: 65537, or 256 bits that are all one.

## What it shows

- **MODEXP with an odd modulus and a long exponent is the one large gap.** OpenSSL uses Montgomery multiplication there. [eth_modexp](../../core/eth_modexp/README.md) divides after each product.
- **Identity is Blood on both sides.** It shows what the harness itself costs, about 27 ns, which is in every row.
- A native time includes the Blood code that checks gas and lengths, and the copy of its result.

## Method

[measure.py](../../experiments/pure-hashes/measure.py) holds the rule. Its pairs, floor and control are those of the [workload rule](../../experiments/workloads/RULE.md): 36 alternating pairs per case, a new process per batch, native against native first with every interval inside 0.95 to 1.05, and no batch under 50 ms. The shortest was 73.9 ms. Every batch had to repeat the published or independently computed answer and price. No pair was dropped. [timing.json](timing.json) has all batches.

| Item | Value |
|---|---|
| Machine | 4 virtual CPUs of an Intel Xeon, pinned to CPU 3, Linux 6.18.44 x86_64. The others were at most 0.2% busy |
| Program | One `--release` binary with both backends, Blood 0.0.22. SHA-256 `22a53787e9938dbe…` |
| Native | OpenSSL 3.0.13 for the hashes and MODEXP, evmone 0.26.0 for BLAKE2 F |

```bash
. "$S/env"
bash experiments/pure-hashes/build.sh NEW_DIR
taskset -c 3 python3 -B experiments/pure-hashes/measure.py NEW_DIR NEW_OUT.json
```

## Limits

- One machine, warm, with one fixed input per case. It says nothing about other CPUs, other inputs or the worst case for the gas paid. The kit labels every row `screen-only`.
- **Earlier runs, not used here:** the hash cases ran once before with 30 pairs, and MODEXP twice with a simpler script without a control. Their ratios were close to these. The pairs were raised to 36 and MODEXP was added after those results were known.
- Speed says nothing about safety. Nobody has reviewed the arithmetic in Blood.

## Next decision

Whether to add Montgomery multiplication to `eth_modexp`. It would need a second path, because it works for odd moduli only.
