#!/usr/bin/env python3
"""Hash allocations and logs with the pinned Python trie, rlp and eth-hash.

stdin {"id","post","logs"} -> stdout {"id","stateRoot","logsHash"}, one JSON object per line.
A Blood root program that takes the same lines can replace or check this one.
"""
import json
import sys

from eth_hash.auto import keccak
import rlp
from trie import HexaryTrie


def raw(text):
    return bytes.fromhex(text[2:])


def number(text):
    value = int(text, 16)
    return value.to_bytes((value.bit_length() + 7) // 8, "big")


def root(items):
    trie = HexaryTrie({})
    for key, value in items:
        trie[keccak(key)] = value
    return trie.root_hash


def state_root(post):
    accounts = []
    for address, account in post.items():
        slots = [(int(k, 16).to_bytes(32, "big"), rlp.encode(number(v)))
                 for k, v in account["storage"].items() if int(v, 16)]
        accounts.append((raw(address), rlp.encode(
            [number(account["nonce"]), number(account["balance"]), root(slots), keccak(raw(account["code"]))])))
    return root(accounts)


def logs_hash(logs):
    return keccak(rlp.encode([[raw(l["address"]), [raw(t) for t in l["topics"]], raw(l["data"])] for l in logs]))


if __name__ == "__main__":
    for line in sys.stdin:
        case = json.loads(line)
        print(json.dumps({"id": case["id"], "stateRoot": "0x" + state_root(case["post"]).hex(),
                          "logsHash": "0x" + logs_hash(case["logs"]).hex()}))
