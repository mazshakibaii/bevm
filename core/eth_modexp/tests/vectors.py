"""Vectors for the MODEXP precompile. The expected values are Python's `pow` and the text of the EIPs, or published.

usage: vectors.py write                        rewrites ../vectors_tests.blood, from random inputs only
       vectors.py check PROBE GETH_JSON [COUNT]   compares a program with every published vector and COUNT random ones

GETH_JSON is modexp_eip7883.json of go-ethereum v1.17.12, checked by its hash:
https://raw.githubusercontent.com/ethereum/go-ethereum/d3ba1c855165511672968a391c4b51dbfc8db3a0/core/vm/testdata/precompiles/modexp_eip7883.json
It has its own licence, so nothing of it is copied into this repository.
PROBE reads lines of `GAS 0 INPUT` and answers `halted` or `GAS_USED OUTPUT 0`. See experiments/modexp.
"""
import collections
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys

GETH_SHA256 = "b66970a383617ebbd036460547e555967b1ce953e3d2a2f5969d5fdff1719983"
SEED = 7883
ANY_GAS = 2**64 - 1
EDGES = (0, 1, 2, 7, 8, 9, 15, 16, 17, 24, 31, 32, 33, 40, 63, 64, 65, 96, 128)


def published(path):
    raw = Path(path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == GETH_SHA256, "another file"
    rows = [(r["Name"], bytes.fromhex(r["Input"]), r["Gas"], bytes.fromhex(r["Expected"])) for r in json.loads(raw)]
    assert len(rows) == 45
    for name, data, gas, output in rows:  # The model below agrees with every one of them.
        assert model(data) == (gas, output), name
    return rows


def model(data):
    """EIP-198 with EIP-7823 and EIP-7883. The exponent's head is its first 32 bytes, as EIP-198 says. None is a halt."""
    data = data + bytes(96 + 3 * 1024)
    b, e, m = (int.from_bytes(data[at:at + 32], "big") for at in (0, 32, 64))
    if max(b, e, m) > 1024:
        return None
    base, exponent, modulus = data[96:96 + b], data[96 + b:96 + b + e], data[96 + b + e:96 + b + e + m]
    longest = max(b, m)
    work = 16 if longest <= 32 else 2 * ((longest + 7) // 8) ** 2
    rounds = 16 * max(e - 32, 0) + max(int.from_bytes(exponent[:32], "big").bit_length() - 1, 0)
    x, n, p = (int.from_bytes(part, "big") for part in (base, exponent, modulus))
    return max(500, work * max(rounds, 1)), (pow(x, n, p) if p else 0).to_bytes(m, "big")


def pack(base, exponent, modulus):
    return b"".join(len(x).to_bytes(32, "big") for x in (base, exponent, modulus)) + base + exponent + modulus


def operand(rng, size):
    """Runs of 00 and ff reach the rare branches of a long division. Random bytes almost never do."""
    kind = rng.randrange(6)
    if kind < 2:
        return rng.randbytes(size)
    if kind == 2:
        words = (0, 1, 2**63 - 1, 2**63, 2**63 + 1, 2**64 - 2, 2**64 - 1)
        return b"".join(rng.choice(words).to_bytes(8, "big") for _ in range(size // 8 + 1))[-size:] if size else b""
    if kind == 3:  # Leading zeros
        zeros = rng.randrange(size + 1)
        return bytes(zeros) + rng.randbytes(size - zeros)
    if kind == 4:
        return rng.choice((b"\0", b"\xff")) * size
    return (rng.randrange(4) % 256**size).to_bytes(size, "big")


def modulus(rng, size, kind):
    n = int.from_bytes(operand(rng, size), "big")
    if size == 0 or kind == "any":
        pass
    elif kind == "odd":
        n |= 1
    elif kind == "even":  # Some with many factors of two
        shift = rng.randrange(1, 8 * size)
        n = (n >> shift | 1) << shift
    elif kind == "power":
        n = 1 << rng.randrange(8 * size)
    else:
        n = {"zero": 0, "one": 1}[kind]
    return n.to_bytes(size, "big")


def generated(rng, kinds, sizes, exponents):
    for kind in kinds:
        size = rng.choice(sizes)
        base = operand(rng, rng.choice((size, size, rng.choice(sizes))))
        yield kind, pack(base, operand(rng, rng.choice(exponents)), modulus(rng, size, kind))


def write():
    groups = {}
    rng = random.Random(SEED)
    for kind, name in (("odd", "odd moduli"), ("even", "even moduli"), ("power", "powers of two"), ("any", "any moduli")):
        groups[name] = [data for _, data in generated(rng, [kind] * 16, EDGES[1:-1], (0, 1, 2, 5, 32, 33, 40, 81, 216))]
    tests = []
    for name, group in groups.items():
        for at in range(0, len(group), 4):  # The VM limits the memory of one test.
            rows = [(data, *model(data)) for data in group[at:at + 4]]
            text = "".join(f"{data.hex()} {gas} {output.hex()}\n" for data, gas, output in rows)
            tests.append(f'test "vectors, {name}, from {at}" {{\n    assert mxt_vectors("{text}")? == {len(rows)}\n}}\n')
    Path(__file__).resolve().parents[1].joinpath("vectors_tests.blood").write_text(
        "/// Written by tests/vectors.py, which says where the expected values come from.\n"
        "namespace eth_modexp\n\n" + "\n".join(tests))
    print(sum(map(len, groups.values())), "vectors")


def check(probe, geth, count):
    cases = [("published", data) for _, data, _, _ in published(geth)]
    rng = random.Random(SEED + 1)
    kinds = rng.choices(("odd", "even", "power", "zero", "one", "any"), (40, 30, 10, 2, 3, 15), k=count)
    cases += generated(rng, kinds, EDGES + tuple(range(129)), EDGES + (3, 3, 4, 5))
    large = rng.choices(("odd", "even", "power"), k=count // 20)
    cases += generated(rng, large, (129, 200, 256, 257, 384, 511, 512, 513, 768, 1023, 1024), (1, 3, 32, 33, 64))
    for data in [data for _, data in cases[:len(cases) // 10]]:
        cases.append(("cut short", data[:rng.randrange(len(data) + 1)]))
    lines, wants, names = [], [], []
    for name, data in cases:
        want = model(data)
        tries = [(ANY_GAS, want)]
        if want:
            tries += [(want[0], want), (want[0] - 1, None)]
        for gas, answer in tries:
            lines.append(f"{gas} 0 {data.hex()}\n")
            wants.append(f"{answer[0]} {answer[1].hex()} 0" if answer else "halted")
            names.append(name)
    run = subprocess.run([probe], input="".join(lines), capture_output=True, text=True, timeout=3000)
    got = run.stdout.splitlines()
    assert run.returncode == 0 and len(got) == len(wants), (run.returncode, len(got), len(wants), run.stderr[-500:])
    bad = [i for i in range(len(wants)) if got[i] != wants[i]]
    for i in bad[:5]:
        print(f"FAIL {names[i]}: {lines[i][:300].strip()}\n  want {wants[i][:200]}\n  got  {got[i][:200]}")
    print(f"seed {SEED + 1}: {len(cases)} inputs {dict(collections.Counter(name for name, _ in cases))}")
    print(f"{len(wants) - len(bad)}/{len(wants)} answers equal")
    sys.exit(bool(bad))


if sys.argv[1] == "write":
    write()
else:
    check(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 20000)
