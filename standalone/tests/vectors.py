"""Regenerate vectors.json: TX_PYTHON -B standalone/tests/vectors.py. Needs adapters/tx/requirements.txt.

eth_keys signs in Python, while the executable recovers with a native library. Keys 1 to 4 are public toy values.
Key 1 sends every transaction. The precompile inputs come from adapters/precompile/tests/cli.rs.
"""
import json
from pathlib import Path
import re

from eth_hash.auto import keccak
from eth_keys import KeyAPI
from eth_keys.backends import NativeECCBackend
import rlp

ROOT = Path(__file__).resolve().parents[2]
KEYS = KeyAPI(NativeECCBackend)
TARGET, DELEGATE = bytes.fromhex("11" * 20), bytes.fromhex("22" * 20)
GAS = 1 << 24  # The EIP-7825 limit.
CHAINS = {"1": 1, "1337": 1337, "max": 2**64 - 1}


def b(n):
    return n.to_bytes((n.bit_length() + 7) // 8, "big")


def sign(key, message):
    v, r, s = KEYS.PrivateKey(key.to_bytes(32, "big")).sign_msg_hash(keccak(message)).vrs
    return v, b(r), b(s)


def legacy(chain, protected=True):
    items = [b"", b(9), b(GAS), TARGET, b"", b""]
    v, r, s = sign(1, rlp.encode(items + ([b(chain), b"", b""] if protected else [])))
    return "0x" + rlp.encode(items + [b(v + (35 + 2 * chain if protected else 27)), r, s]).hex()


def typed(kind, chain, to=TARGET, data=b"", tuples=()):
    fees = [b(9)] if kind == 1 else [b(1), b(9)]
    extra = {3: [b(1), [b"\x01" + bytes(31)]], 4: [list(tuples)]}.get(kind, [])
    items = [b(chain), b"", *fees, b(GAS), to, b"", data, [], *extra]
    v, r, s = sign(1, bytes([kind]) + rlp.encode(items))
    return "0x" + (bytes([kind]) + rlp.encode(items + [b(v), r, s])).hex()


def authorization(key, chain):
    v, r, s = sign(key, b"\x05" + rlp.encode([b(chain), DELEGATE, b""]))
    return [b(chain), DELEGATE, b"", b(v), r, s]


def main():
    out = {"chains": {}, "direct": {}, "addresses": {k: KEYS.PrivateKey(k.to_bytes(32, "big")).public_key.to_address() for k in range(1, 5)}}
    for name, chain in CHAINS.items():
        # Key 2 signs for this chain, key 3 for any chain and key 4 for another chain.
        tuples = [authorization(2, chain), authorization(3, 0), authorization(4, 2)]
        out["chains"][name] = {"legacy": legacy(chain), **{f"type {k}": typed(k, chain, tuples=tuples) for k in range(1, 5)}}
    out["unprotected"] = legacy(0, protected=False)
    source = (ROOT / "adapters/precompile/tests/cli.rs").read_text().split("const VALID", 1)[1].split("const EDGE", 1)[0]
    for name, address, data in re.findall(r'^    \("([^"]+)", (0x[0-9a-f]+), \d+, "([0-9a-f]*)"', source, re.M):
        out["direct"][name] = typed(2, 1, int(address, 16).to_bytes(20, "big"), bytes.fromhex(data))
    Path(__file__).with_suffix(".json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
