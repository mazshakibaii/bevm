"""Write the signatures: cases.py NEW_DIR. Plain integers and SHA-256, so the answers come from no library.

valid.bin holds 256 signatures with a low s, as in a block. edge.bin holds limits, damaged and refused ones.
A record is the digest, r, s, one byte of parity, one byte that says whether a key exists, and the key's x and y.
"""
import hashlib
from pathlib import Path
import sys

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    m = 3 * a[0] * a[0] * pow(2 * a[1], -1, P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P


def mul(k, a):
    out = None
    for bit in bin(k % N)[2:]:
        out = add(out, out)
        if bit == "1":
            out = add(out, a)
    return out


def recover(z, r, s, parity):
    """SEC 1, 4.1.6 for a point whose x is r itself, which is all that Ethereum allows."""
    if parity > 1 or not 0 < r < N or not 0 < s < N:
        return None
    y = pow(r**3 + 7, (P + 1) // 4, P)
    if y * y % P != (r**3 + 7) % P:
        return None
    y = y if y % 2 == parity else P - y
    back = pow(r, -1, N)
    return add(mul(s * back, (r, y)), mul(-z * back, G))


def number(*label):
    return int.from_bytes(hashlib.sha256(repr(label).encode()).digest(), "big")


def sign(z, key, nonce, low=True):
    r, y = mul(nonce, G)
    assert r < N  # Otherwise the parity byte could not name the point.
    s = pow(nonce, -1, N) * (z + r * key) % N
    parity = y % 2
    if (s > N // 2) == low:
        s, parity = N - s, 1 - parity
    return z, r, s, parity


def valid():
    for i in range(256):
        key = number("key", i) % N
        case = sign(number("digest", i), key, number("nonce", i) % N)
        assert recover(*case) == mul(key, G)
        yield case


def edge():
    top = 2**256 - 1
    z, r, s, parity = good = sign(number("edge"), 12345, 67890)
    yield good
    yield from ((z, r, s, v) for v in (1 - parity, 2, 3, 27, 255))
    yield from ((z, a, s, parity) for a in (0, N - 1, N, N + 1, P - 1, P, top))
    yield from ((z, r, b, parity) for b in (0, 1, N // 2, N // 2 + 1, N - 1, N, N + 1, top))
    yield 0, 0, 0, 0
    yield from ((d, r, s, parity) for d in (0, 1, N - 1, N, N + 1, top))
    yield from ((z, a, s, v) for a in range(1, 33) for v in (0, 1))  # About half are the x of no point.
    for i in range(1, 9):  # With s = z / k both products are the same point, so the key is infinity, or with -z / k its double.
        x, y = mul(i, G)
        yield from ((z, x, t * z * pow(i, -1, N) % N, y % 2) for t in (1, -1))
    for i in range(32):
        yield sign(number("high", i), number("key", i) % N, number("other", i) % N, low=False)
        yield (z, number("r", i), number("s", i), i % 2)


def record(case):
    z, r, s, parity = case
    key = recover(*case)
    return b"".join(v.to_bytes(32, "big") for v in (z, r, s)) + bytes([parity, key is not None]) + b"".join(v.to_bytes(32, "big") for v in key or (0, 0))


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True)
    for name, cases in (("valid", valid()), ("edge", edge())):
        rows = [record(c) for c in cases]
        (out / f"{name}.bin").write_bytes(b"".join(rows))
        print(f"{name}: {len(rows)} signatures, {sum(r[97] for r in rows)} with a key")


if __name__ == "__main__":
    main()
