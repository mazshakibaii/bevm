"""Check the direct crypto precompiles against published vectors and plain-integer models. Usage: check.py BIN GETH_DIR

Expected values never come from the libraries under test. Geth's vectors are pinned by test.sh. The models below are the
textbook formulas over Python integers, used only on small seeded sets.
"""
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

BIN, GETH = sys.argv[1], Path(sys.argv[2])
rng = random.Random(72)
cases = []  # (group, input line, expected line)


def call(group, address, gas, data, used, output=b""):
    """`used` None means that the call halts."""
    want = "halted" if used is None else f"{used} {output.hex()}"
    cases.append((group, f"{address} {gas} {data.hex()}", want))


def priced(group, address, data, cost, output=b""):
    """The result at a generous limit and at the exact cost, and out of gas one below."""
    call(group, address, 16_777_216, data, cost, output)
    call(group, address, cost, data, cost, output)
    if cost:
        call(group, address, cost - 1, data, None)


def word(n):
    return n.to_bytes(32, "big")


# Published vectors, all of them.
for name, address, total in (("ecRecover", 1, 5), ("modexp_eip7883", 5, 45), ("blake2F", 9, 5), ("p256Verify", 256, 782)):
    rows = json.loads((GETH / f"{name}.json").read_text())
    assert len(rows) == total, name
    for row in rows:
        data = bytes.fromhex(row["Input"])
        if row["Gas"] > 16_777_216:
            call(name, address, row["Gas"], data, row["Gas"], bytes.fromhex(row["Expected"]))
        else:
            priced(name, address, data, row["Gas"], bytes.fromhex(row["Expected"]))
rows = json.loads((GETH / "fail-blake2f.json").read_text())
assert len(rows) == 4
for row in rows:
    call("blake2F invalid", 9, 1 << 24, bytes.fromhex(row["Input"]), None)

# NIST and the RIPEMD-160 authors' digests, and the word cost at its edges.
SHA = {b"": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
       b"abc": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"}
RIPEMD = {b"": "9c1185a5c5e9fc54612808977ee8f548b2258d31", b"abc": "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc",
          b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq": "12a053384a9c0c88e405a06c27dcf49ada62eb2b"}
for data, digest in SHA.items():
    priced("sha256", 2, data, 60 + 12 * ((len(data) + 31) // 32), bytes.fromhex(digest))
for data, digest in RIPEMD.items():
    priced("ripemd160", 3, data, 600 + 120 * ((len(data) + 31) // 32), bytes(12) + bytes.fromhex(digest))
for size in (0, 1, 31, 32, 33, 64, 65, 5000):
    data = rng.randbytes(size)
    words = (size + 31) // 32
    priced("identity", 4, data, 15 + 3 * words, data)
    priced("sha256", 2, data, 60 + 12 * words, hashlib.sha256(data).digest())

# BLAKE2b of one block is F with 12 rounds. hashlib has its own implementation of it.
for size in (0, 1, 64, 127, 128):
    data = rng.randbytes(size)
    iv = [0x6A09E667F3BCC908, 0xBB67AE8584CAA73B, 0x3C6EF372FE94F82B, 0xA54FF53A5F1D36F1,
          0x510E527FADE682D1, 0x9B05688C2B3E6C1F, 0x1F83D9ABFB41BD6B, 0x5BE0CD19137E2179]
    iv[0] ^= 0x01010040
    state = b"".join(x.to_bytes(8, "little") for x in iv)
    block = (12).to_bytes(4, "big") + state + data.ljust(128, b"\0") + size.to_bytes(16, "little") + b"\1"
    priced("blake2F", 9, block, 12, hashlib.blake2b(data).digest())
    call("blake2F invalid", 9, 1 << 24, block[:-1] + b"\2", None)


# MODEXP: EIP-7823 and EIP-7883 over Python's pow.
def modexp(sizes, body, output=None):
    b, e, m = sizes
    data = b"".join(map(word, sizes)) + body
    if max(sizes) > 1024:
        return call("modexp limits", 5, 1 << 24, data, None)
    full = body.ljust(b + e + m, b"\0")
    base, exp, mod = (int.from_bytes(x, "big") for x in (full[:b], full[b:b + e], full[b + e:b + e + m]))
    head = int.from_bytes(full[b:b + min(e, 32)], "big")
    longest = max(b, m)
    work = 16 if longest <= 32 else 2 * ((longest + 7) // 8) ** 2
    cost = max(500, work * max(1, 16 * max(0, e - 32) + max(0, head.bit_length() - 1)))
    if cost > 1 << 24:
        return call("modexp", 5, 1 << 24, data, None)
    priced("modexp", 5, data, cost, (pow(base, exp, mod) if mod else 0).to_bytes(m, "big"))


for _ in range(400):
    sizes = [rng.choice((0, 1, 2, 8, 31, 32, 33, 64, 65, 128, 256)) for _ in range(3)]
    parts = [rng.choice((bytes(n), rng.randbytes(n), rng.randbytes(n), b"\xff" * n, bytes(max(0, n - 1)) + b"\1"[:n]))
             for n in sizes]
    body = b"".join(parts)
    modexp(sizes, body)
    modexp(sizes, body[:rng.randrange(len(body) + 1)])
for sizes in ((1024, 1, 1024), (1, 1024, 1), (1024, 1024, 1024), (1024, 3, 1023)):
    modexp(sizes, rng.randbytes(sum(sizes)))
for i in range(3):
    for size in (1025, 1 << 64, (1 << 256) - 1):
        modexp([size if i == j else 1 for j in range(3)], b"\2\3\5")
for size in (0, 1, 31, 32, 95, 96):
    priced("modexp", 5, bytes(size), 500)

# secp256k1 by the affine group law.
P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    slope = 3 * a[0] ** 2 * pow(2 * a[1], -1, P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (slope * slope - a[0] - b[0]) % P
    return x, (slope * (a[0] - x) - a[1]) % P


def mul(k, point):
    out = None
    while k:
        if k & 1:
            out = add(out, point)
        point, k = add(point, point), k >> 1
    return out


def recovery(digest, r, s, parity, key):
    """Both seams: the bare recovery, and address 1 without its address when the key is invalid."""
    body = word(r) + word(s)
    want = "invalid" if key is None else (word(key[0]) + word(key[1])).hex()
    cases.append(("recover", f"recover {parity} {(digest + body).hex()}", want))
    if key is None:
        priced("ecrecover invalid", 1, digest + word(27 + parity) + body, 3000)


for i in range(24):
    secret, k, digest = rng.randrange(1, N), rng.randrange(1, N), rng.randbytes(32)
    x, y = mul(k, G)
    s = pow(k, -1, N) * (int.from_bytes(digest, "big") + x * secret) % N
    parity = y & 1
    if i % 2:  # The other of the two valid s values, so high and low s both appear.
        s, parity = N - s, parity ^ 1
    recovery(digest, x, s, parity, mul(secret, G))
recovery(digest, 0, s, 0, None)
recovery(digest, x, 0, 0, None)
recovery(digest, N, s, 0, None)
recovery(digest, x, N, 1, None)
recovery(digest, 2**256 - 1, 2**256 - 1, 0, None)
recovery(digest, 5, s, 0, None)  # 5**3 + 7 has no square root mod P.
assert pow(5**3 + 7, (P - 1) // 2, P) == P - 1
cases.append(("recover", f"recover 2 {(digest + word(x) + word(s)).hex()}", "invalid"))
# A wrong length is the caller's mistake, never an invalid signature.
cases.append(("recover", f"recover 0 {(digest + word(x) + word(s)[:31]).hex()}", "fault"))
cases.append(("recover", f"recover 0 {(digest + word(x) + word(s) + b'x').hex()}", "fault"))
for v in (0, 1, 26, 29, 27 + (1 << 8), 27 + (1 << 255)):
    priced("ecrecover invalid", 1, digest + word(v) + word(x) + word(s), 3000)
for size in (0, 32, 96):  # The missing bytes are zeros, so s is zero.
    priced("ecrecover invalid", 1, (digest + word(27) + word(x) + word(s))[:size], 3000)

# P256VERIFY: every length but 160 is a plain failure. EIP-7951's curve, with its bounds.
good = next(bytes.fromhex(r["Input"]) for r in json.loads((GETH / "p256Verify.json").read_text()) if r["Expected"])
P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
for data in (b"", good[:-1], good + b"\0"):
    priced("p256 invalid", 256, data, 6900)
for at, values in ((1, (0, P256_N, 2**256 - 1)), (2, (0, P256_N, 2**256 - 1)),
                   (3, (0, 1, P256_P, 2**256 - 1)), (4, (0, 1, P256_P, 2**256 - 1))):
    for value in values:
        priced("p256 invalid", 256, good[:32 * at] + word(value) + good[32 * at + 32:], 6900)
priced("p256 invalid", 256, good[:96] + bytes(64), 6900)

run = subprocess.run([BIN], input="".join(line + "\n" for _, line, _ in cases), capture_output=True, text=True, timeout=300, env={})
got = run.stdout.splitlines()
if run.returncode or len(got) != len(cases):
    sys.exit(f"exit {run.returncode}, {len(got)} of {len(cases)} answers {run.stderr[-500:]}")
totals, failed = {}, 0
for (group, line, want), answer in zip(cases, got):
    row = totals.setdefault(group, [0, 0])
    row[1] += 1
    if answer == want:
        row[0] += 1
    else:
        failed += 1
        if failed <= 10:
            print(f"FAIL {group}: {line[:200]}\n  want {want[:160]}\n  got  {answer[:160]}")
for group, (passed, total) in totals.items():
    print(f"{group}: {passed}/{total}")
if failed:
    sys.exit(f"{failed} of {len(cases)} failed")
print(f"ok {len(cases)} passed")
