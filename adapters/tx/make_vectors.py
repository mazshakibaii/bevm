#!/usr/bin/env python3
"""Regenerate tests/test_tx_vectors.json. Extra dependency: coincurve==21.0.0 (libsecp256k1).

Signing uses libsecp256k1, while the oracle recovers with eth_keys' native backend. Keys are the public toy values
1 and 2. Their addresses are well-known literals. No row holds value on any network.
"""
import json
from pathlib import Path

from coincurve import PrivateKey
from eth_hash.auto import keccak
import rlp

ADDRESS = {1: "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf", 2: "0x2b5ad5c4795c026514f8317c7a215e218dccd6cf"}
TO = bytes.fromhex("11" * 20)
SLOT = bytes(31) + b"\x01"
CALL = ("gasLimit", "to", "value", "data")
FEES = ("maxPriorityFeePerGas", "maxFeePerGas")


def b(n):
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def sign(key, message):
    sig = PrivateKey(key.to_bytes(32, "big")).sign_recoverable(keccak(message), hasher=None)
    return sig[64], b(int.from_bytes(sig[:32], "big")), b(int.from_bytes(sig[32:64], "big"))


def vector(name, kind, key, names, items, gas, protected=False, **lists):
    prefix = bytes([kind]) if kind else b""
    parity, r, s = sign(key, prefix + rlp.encode(items + ([b(1), b"", b""] if protected else [])))
    v = parity if kind else parity + (37 if protected else 27)
    raw = prefix + rlp.encode(items + [b(v), r, s])
    fields = {n: "0x" + i.hex() for n, i in zip((*names, "v", "r", "s"), items + [b(v), r, s]) if isinstance(i, bytes)}
    return {"name": name, "txbytes": "0x" + raw.hex(), "decoded": {"status": "decoded", "type": kind, **fields, **lists},
            "sender": ADDRESS[key], "hash": "0x" + keccak(raw).hex(), "intrinsicGas": hex(gas)}


def main():
    legacy = ("nonce", "gasPrice", *CALL)
    fee = ("chainId", "nonce", *FEES, *CALL, "accessList")
    parity, r, s = sign(2, b"\x05" + rlp.encode([b(1), TO, b""]))
    head = [b(1), b"", b(1), b(9), b(100000), TO, b"", b"", []]
    valid = [
        # 21000 + 32000 create + 2 for one init code word + 3 non-zero bytes at 16
        vector("legacy pre-155 create", 0, 1, legacy, [b(3), b(9), b(90000), b"", b"", b"\x60\x01\x50"], 53050),
        # 21000 + one zero byte at 4 + two non-zero bytes at 16
        vector("legacy EIP-155 call data", 0, 2, legacy, [b"", b(9), b(50000), TO, b(7), b"\x00\xff\x01"], 21036, True),
        # 21000 + 2400 address + 1900 slot
        vector("access list", 1, 1, ("chainId", *legacy, "accessList"),
               [b(1), b(1), b(9), b(60000), TO, b(5), b"", [[TO, [SLOT]]]], 25300,
               accessList=[{"address": "0x" + "11" * 20, "storageKeys": ["0x" + "00" * 31 + "01"]}]),
        vector("dynamic fee", 2, 2, fee, [b(1), b(2), b(1), b(9), b(21000), TO, b(5), b"", []], 21000, accessList=[]),
        vector("blob", 3, 1, (*fee, "maxFeePerBlobGas", "blobVersionedHashes"),
               head + [b(1), [b"\x01" + bytes(31)]], 21000,
               accessList=[], blobVersionedHashes=["0x01" + "00" * 31]),
        # 21000 + 25000 per authorization
        vector("set code", 4, 1, (*fee, "authorizationList"), head + [[[b(1), TO, b"", b(parity), r, s]]], 46000, accessList=[],
               authorizationList=[{"chainId": "0x01", "address": "0x" + "11" * 20, "nonce": "0x",
                                   "yParity": "0x" + b(parity).hex(), "r": "0x" + r.hex(), "s": "0x" + s.hex()}]),
    ]
    path = Path(__file__).resolve().parents[2] / "tests/test_tx_vectors.json"
    path.write_text(json.dumps({"valid": valid}, indent=1) + "\n")


if __name__ == "__main__":
    main()
