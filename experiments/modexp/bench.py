"""Time the two programs of build.sh on the same MODEXP inputs. usage: bench.py PURE NATIVE [--smoke]

Prints one JSON line for each case: the cost in gas and the median nanoseconds a call for each side. Run it on an idle
machine, with nothing building beside it. --smoke makes one call of each case to test the script, and prints no times.
Every output is compared with Python's pow, so a wrong answer cannot be timed.
"""
import json
import random
import statistics
import subprocess
import sys

ROUNDS, TARGET_NS = 7, 50_000_000
rng = random.Random(5)
SIZES = (8, 32, 64, 128, 256, 512, 1024)
EXPONENTS = {"65537": b"\1\0\1", "ff x 32": b"\xff" * 32}


def cases():
    for size in SIZES:
        for parity in ("odd", "even"):
            for name, exponent in EXPONENTS.items():
                if size > 512 and len(exponent) > 3:
                    continue  # Over 8 million gas a call
                modulus = b"\xff" + rng.randbytes(size - 2) + (b"\xff" if parity == "odd" else b"\xfe")
                yield f"{size} bytes, {parity}, exponent {name}", rng.randbytes(size), exponent, modulus
    # Gas pays 16 a bit here for up to two products, the least of any input.
    yield "32 bytes, all ff", b"\xff" * 32, b"\xff" * 32, b"\xff" * 32
    yield "zero exponent of 32 bytes", b"\xff" * 32, bytes(32), b"\xff" * 32
    yield "long base, short modulus", b"\xff" * 1024, b"\1", b"\xff" * 8
    yield "long exponent, short modulus", b"\xff" * 8, b"\xff" * 1024, b"\xff" * 8


def call(program, iterations, data, want):
    line = f"{2**64 - 1} {iterations} {data.hex()}\n"
    run = subprocess.run([program], input=line, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr
    gas, output, elapsed = run.stdout.split(" ")
    assert bytes.fromhex(output) == want, "wrong output"
    return int(gas), int(elapsed)


programs, smoke = dict(zip(("pure", "native"), sys.argv[1:3])), sys.argv[3:] == ["--smoke"]
for name, base, exponent, modulus in cases():
    data = b"".join(len(x).to_bytes(32, "big") for x in (base, exponent, modulus)) + base + exponent + modulus
    want = pow(*(int.from_bytes(x, "big") for x in (base, exponent, modulus))).to_bytes(len(modulus), "big")
    if smoke:
        costs = {call(program, 1, data, want)[0] for program in programs.values()}
        assert len(costs) == 1, costs
        print(json.dumps({"case": name, "gas": costs.pop(), "smoke": True}))
        continue
    count = {side: max(1, TARGET_NS * 10 // max(1, call(p, 10, data, want)[1])) for side, p in programs.items()}
    times = {side: [] for side in programs}
    for i in range(ROUNDS):  # The sides take turns to go first.
        for side in sorted(programs, reverse=i % 2 == 1):
            gas, elapsed = call(programs[side], count[side], data, want)
            times[side].append(elapsed / count[side])
    print(json.dumps({"case": name, "gas": gas, **{f"{s}_ns": round(statistics.median(t)) for s, t in times.items()}}), flush=True)
