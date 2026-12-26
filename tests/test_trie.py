"""State root and logs hash checks at the JSONL seam of core/eth_trie.

Set ETH_TRIE to the binary from `blood build eth_trie_cli.cli.main --release -o "$ETH_TRIE"`. The differential case also
needs the trie, rlp and eth-hash pins from experiments/dvp/requirements.txt.
"""
import json
import os
import random
import subprocess
import unittest

BINARY = os.environ.get("ETH_TRIE")
# keccak256(rlp("")) and keccak256(rlp([])).
EMPTY_ROOT = "0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
EMPTY_LOGS = "0x1dcc4de8dec75d7aab85b567b6ccd41ad312451b948a7413f0a142fd40d49347"
# EEST state_tests constant_gas[fork_Osaka-LOG1-state_test]: its post state, receipt logs and both published hashes.
POST = {
    "0xf6c3a9edc1afa0ad5b720e4d42e1437c43d3b3ff": {
        "nonce": "0x01", "balance": "0x033b2e3c9fd0803ce7f0f8c6", "code": "0x", "storage": {},
    },
    "0x177effe857ce54c285cd17403e11fb6b61eeba94": {
        "nonce": "0x01", "balance": "0x00", "code": "0x6000515060006000600000", "storage": {},
    },
    "0x57ae37b6a9d50c861278223e008bba1b8e055279": {
        "nonce": "0x01", "balance": "0x00", "code": "0x60005150600060006000a100", "storage": {},
    },
    "0xe500bc4e9bd8c4a6f74dd3b56286ef9b32103be7": {
        "nonce": "0x01",
        "balance": "0x00",
        "code": (
            "0x7357ae37b6a9d50c861278223e008bba1b8e055279315073177effe857ce54c285cd17403e11fb6b61eeba9431505a"
            "6000600060006000600073177effe857ce54c285cd17403e11fb6b61eeba945af1505a90035a60006000600060006000"
            "7357ae37b6a9d50c861278223e008bba1b8e0552795af1505a90035a600060006000600060007357ae37b6a9d50c8612"
            "78223e008bba1b8e0552795af1505a90038290036100015581900361000055600060006000600060007357ae37b6a9d5"
            "0c861278223e008bba1b8e0552798661027101f1600255600060006000600060007357ae37b6a9d50c861278223e008b"
            "ba1b8e0552798661027201f160035500"
        ),
        "storage": {"0x01": "0x02ee", "0x00": "0x02ee", "0x03": "0x01"},
    },
    "0x2adc25665018aa1fe0e6bc666dac8fc2697ff9ba": {
        "nonce": "0x00", "balance": "0x04822b", "code": "0x", "storage": {},
    },
}
LOGS = [{"address": "0x57ae37b6a9d50c861278223e008bba1b8e055279", "topics": ["0x" + "00" * 32], "data": "0x"}] * 3
STATE_ROOT = "0xa717a02bc948cbd46111fceec066ee121b3d2c834e7be998e45c8c07069064b0"
LOGS_HASH = "0x09985299b3e51b49fbe48f83f0d62e3048d9911c71abd46de0d9d4f7347f784b"
A = "0x" + "11" * 20


def account(**changes):
    return {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}, **changes}


def run(text):
    done = subprocess.run([BINARY], input=text.encode(), capture_output=True, timeout=60)
    return done.returncode, [json.loads(line) for line in done.stdout.splitlines()]


@unittest.skipUnless(BINARY, "set ETH_TRIE")
class Commitment(unittest.TestCase):
    def one(self, post, logs=()):
        code, rows = run(json.dumps({"id": "x", "post": post, "logs": list(logs)}) + "\n")
        self.assertEqual((code, len(rows), set(rows[0])), (0, 1, {"id", "stateRoot", "logsHash"}), rows)
        return rows[0]["stateRoot"], rows[0]["logsHash"]

    def test_empty(self):
        self.assertEqual(self.one({}), (EMPTY_ROOT, EMPTY_LOGS))

    def test_published_fixture(self):
        self.assertEqual(self.one(POST, LOGS), (STATE_ROOT, LOGS_HASH))

    def test_order_padding_and_zero_slots_do_not_change_the_root(self):
        post = {}
        for address, value in reversed(POST.items()):
            slots = {"0x" + key[2:].zfill(64): word for key, word in reversed(value["storage"].items())}
            slots["0x99"] = "0x00"
            post["0x" + address[2:].upper()] = {**value, "nonce": "0x" + value["nonce"][2:].zfill(16), "storage": slots}
        self.assertEqual(self.one(post)[0], STATE_ROOT)

    def test_log_order_changes_the_hash(self):
        other = {"address": A, "topics": [], "data": "0x01"}
        self.assertNotEqual(self.one({}, [*LOGS, other]), self.one({}, [other, *LOGS]))

    def test_refused_lines_keep_their_id_and_place(self):
        ok = {"id": "x", "post": {}, "logs": []}
        log = {"address": A, "topics": [], "data": "0x"}
        bad = {
            "unknown field": {**ok, "stateRoot": EMPTY_ROOT},
            "missing logs": {"id": "x", "post": {}},
            "short address": {**ok, "post": {A[:-2]: account()}},
            "same address twice": {**ok, "post": {"0x" + "aa" * 20: account(), "0x" + "AA" * 20: account()}},
            "missing code": {**ok, "post": {A: {"nonce": "0x0", "balance": "0x0", "storage": {}}}},
            "unknown account field": {**ok, "post": {A: account(codeHash="0x")}},
            "number nonce": {**ok, "post": {A: account(nonce=1)}},
            "wide nonce": {**ok, "post": {A: account(nonce="0x1" + "00" * 8)}},
            "wide balance": {**ok, "post": {A: account(balance="0x1" + "00" * 32)}},
            "empty quantity": {**ok, "post": {A: account(balance="0x")}},
            "no prefix": {**ok, "post": {A: account(balance="10")}},
            "odd code": {**ok, "post": {A: account(code="0x1")}},
            "not hex": {**ok, "post": {A: account(code="0xzz")}},
            "same slot twice": {**ok, "post": {A: account(storage={"0x1": "0x00", "0x01": "0x02"})}},
            "storage list": {**ok, "post": {A: account(storage=[])}},
            "post list": {**ok, "post": []},
            "logs object": {**ok, "logs": {}},
            "short topic": {**ok, "logs": [{**log, "topics": ["0x00"]}]},
            "five topics": {**ok, "logs": [{**log, "topics": ["0x" + "00" * 32] * 5}]},
            "unknown log field": {**ok, "logs": [{**log, "logIndex": "0x0"}]},
        }
        lines = [json.dumps({**value, "id": name}) for name, value in bad.items()]
        code, rows = run("\n".join([*lines, json.dumps(ok)]) + "\n")
        self.assertEqual(code, 1)
        self.assertEqual([row["id"] for row in rows], [*bad, "x"])
        for row in rows[:-1]:
            self.assertEqual((set(row), row["status"]), ({"id", "status", "reason"}, "error"), row)
        self.assertEqual(rows[-1]["stateRoot"], EMPTY_ROOT)

    def test_refused_text(self):
        good = json.dumps({"id": "x", "post": {}, "logs": []})
        for text in ["", "{", "[]", "null", good + good, good + " x", good[:-1] + ',"id":"y"}', '{"id":1,"post":{},"logs":[]}']:
            code, rows = run(text + "\n")
            self.assertEqual((code, len(rows), rows[0]["status"]), (1, 1, "error"), text)

    def test_python_trie_agrees(self):
        try:
            import rlp
            from eth_hash.auto import keccak
            from trie import HexaryTrie
        except ImportError:
            self.skipTest("pinned trie and rlp are not installed")

        def number(value):
            return value.to_bytes((value.bit_length() + 7) // 8, "big")

        def root(items):
            trie = HexaryTrie({})
            for key, value in items:
                trie[keccak(key)] = value
            return trie.root_hash

        rng = random.Random(21)
        lines, want = [], []
        for case in range(60):
            post, leaves = {}, []
            # Case 0 has enough slots for deep branches, case 1 enough accounts.
            for _ in range(600 if case == 1 else rng.randrange(1, 12)):
                address, code = rng.randbytes(20), rng.randbytes(rng.choice([0, 1, 55, 56, 300, 24576]))
                nonce, balance = rng.choice([0, 1, 127, 128, 2**64 - 1]), rng.getrandbits(rng.choice([1, 8, 256]))
                slots = {rng.getrandbits(rng.choice([4, 256])): rng.choice([0, 1, 127, 128, rng.getrandbits(256)])
                         for _ in range(3000 if case == 0 and not leaves else rng.randrange(8))}
                storage = root((k.to_bytes(32, "big"), rlp.encode(number(v))) for k, v in slots.items() if v)
                leaves.append((address, rlp.encode([number(nonce), number(balance), storage, keccak(code)])))
                post["0x" + address.hex()] = {"nonce": hex(nonce), "balance": hex(balance), "code": "0x" + code.hex(),
                                             "storage": {hex(k): hex(v) for k, v in slots.items()}}
            logs = [(rng.randbytes(20), [rng.randbytes(32) for _ in range(rng.randrange(5))],
                     rng.randbytes(rng.choice([0, 1, 55, 56, 256, 70000]))) for _ in range(rng.randrange(6))]
            lines.append(json.dumps({"id": str(case), "post": post, "logs": [
                {"address": "0x" + a.hex(), "topics": ["0x" + t.hex() for t in ts], "data": "0x" + d.hex()}
                for a, ts, d in logs]}))
            want.append({"id": str(case), "stateRoot": "0x" + root(leaves).hex(),
                         "logsHash": "0x" + keccak(rlp.encode(logs)).hex()})
        self.assertEqual(run("\n".join(lines) + "\n"), (0, want))


if __name__ == "__main__":
    unittest.main()
