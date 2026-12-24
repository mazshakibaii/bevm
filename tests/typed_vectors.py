"""Regenerate tests/typed_vectors.json: python -B tests/typed_vectors.py. Extra dependency: coincurve==21.0.0.

libsecp256k1 signs, while the adapter recovers with eth_keys. Key 1 sends every transaction and key 2 signs the tuples.
Both are public toy keys with well-known addresses. `authority` is what the signer or libsecp256k1 recovery gives.
"""
import json
from pathlib import Path

from coincurve import PrivateKey, PublicKey
from eth_hash.auto import keccak
import rlp

N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
SENDER, SIGNER = "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf", "0x2b5ad5c4795c026514f8317c7a215e218dccd6cf"
PLAIN, DELEGATE = bytes.fromhex("11" * 20), bytes.fromhex("22" * 20)


def b(n):
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def digest(chain, address, nonce):
    return keccak(b"\x05" + rlp.encode([b(chain), address, b(nonce)]))


def sign(key, message_hash):
    sig = PrivateKey(key.to_bytes(32, "big")).sign_recoverable(message_hash, hasher=None)
    return sig[64], int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:64], "big")


def recovered(message_hash, parity, r, s):
    """The address libsecp256k1 recovers, or None."""
    try:
        key = PublicKey.from_signature_and_message(r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([parity]),
                                                   message_hash, hasher=None)
    except Exception:
        return None
    return "0x" + keccak(key.format(compressed=False)[1:])[12:].hex()


def transaction(to, tuples):
    items = [b(1), b"", b(1), b(9), b(100000), to, b"", b"", [], tuples]
    parity, r, s = sign(1, keccak(b"\x04" + rlp.encode(items)))
    return "0x" + (b"\x04" + rlp.encode(items + [b(parity), b(r), b(s)])).hex()


def main():
    parity, r, s = sign(2, digest(1, DELEGATE, 0))
    good = digest(1, DELEGATE, 0)
    row = lambda sig, chain=1, address=DELEGATE, nonce=0: [b(chain), address, b(nonce), *map(b, sig)]
    signed = lambda chain, address, nonce: row(sign(2, digest(chain, address, nonce)), chain, address, nonce)
    z = int.from_bytes(good, "big") % N
    # R = G and s = z make the key r^-1 (sR - zG) the point at infinity. The low-s twin negates both.
    infinity = (0, GX, z) if z <= N // 2 else (1, GX, N - z)
    off_curve = next(x for x in range(1, 100) if recovered(good, 0, x, s) is None)
    assert recovered(good, *infinity) is None
    cases = {
        "good": (signed(1, DELEGATE, 0), SIGNER),
        "any chain": (signed(0, DELEGATE, 0), SIGNER),
        "other chain": (signed(2, DELEGATE, 0), SIGNER),
        "wrong nonce": (signed(1, DELEGATE, 5), SIGNER),
        "clear": (signed(1, bytes(20), 0), SIGNER),
        "flipped parity": (row((1 - parity, r, s)), recovered(good, 1 - parity, r, s)),
        "parity 2": (row((2, r, s)), None),
        "parity 27": (row((27 + parity, r, s)), None),
        "high s": (row((1 - parity, r, N - s)), None),
        "zero r": (row((parity, 0, s)), None),
        "zero s": (row((parity, r, 0)), None),
        "r is the order": (row((parity, N, s)), None),
        "r is no x coordinate": (row((0, off_curve, s)), None),
        "infinity": (row(infinity), None),
    }
    out = {name: {"tuple": ["0x" + x.hex() for x in item], "authority": authority, "txbytes": transaction(PLAIN, [item])}
           for name, (item, authority) in cases.items()}
    out["runs its code"] = {"txbytes": transaction(bytes.fromhex(SIGNER[2:]), [cases["good"][0]])}
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
