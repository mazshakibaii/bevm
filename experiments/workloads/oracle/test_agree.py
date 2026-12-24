"""Offline checks of agree.py. The receipts root and bloom expectations are published constants, not engine output."""
import copy
import unittest

import agree

S, T, M = "0x" + "33" * 20, "0x" + "11" * 20, "0x" + "2a" * 20
EMPTY = "0x" + "00" * 256


def account(balance, nonce="0x00", storage=None):
    return {"nonce": nonce, "balance": hex(balance), "code": "0x", "storage": storage or {}}


def sample():
    """One hand-worked transfer of 5 wei at gas price 9 and base fee 7."""
    row = {"id": "a", "env": {"currentCoinbase": M, "currentBaseFee": "0x07", "currentGasLimit": "0x030d40"},
           "pre": {S: account(1000000), T: account(0, "0x01")},
           "tx": {"sender": S, "gasLimit": "0x0186a0", "maxFeePerGas": "0x09"}}
    post = {S: account(1000000 - 189000 - 5, "0x01"), T: account(5, "0x01"), M: account(42000)}
    reply = {"id": "a", "status": "accepted", "output": "0x", "gasUsed": 21000, "success": True, "logs": [], "post": post}
    witness = {**copy.deepcopy(reply), "cumulativeGasUsed": 21000, "stateRoot": agree.hexed(agree.roots.state_root(post))}
    summary = {"transactions": 1, "gasUsed": 21000, "gasLimitSum": 100000, "blockGasLimit": 200000, "logsBloom": EMPTY,
               "stateRoot": witness["stateRoot"], "receiptsRoot": agree.hexed(agree.receipts_root([witness])[0])}
    return [row], [witness, summary], [reply, {"elapsedNs": 1, "iterations": 1, "gasUsed": 21000}]


class Agree(unittest.TestCase):
    def test_empty_receipts_root_is_the_empty_trie(self):
        root, bloom = agree.receipts_root([])
        self.assertEqual(agree.hexed(root), "0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421")
        self.assertEqual(bloom, bytes(256))

    def test_agreeing_replies_pass(self):
        self.assertEqual(agree.compare(*sample())["transactions"], 1)

    def test_spelling_of_quantities_and_zero_slots_does_not_matter(self):
        rows, witness, replies = sample()
        replies[0]["post"][T] = {"nonce": "0x1", "balance": "0x0005", "code": "0x", "storage": {"0x0": "0x00"}}
        agree.compare(rows, witness, replies)

    def test_each_difference_is_refused(self):
        def edit(path, value):
            def change(replies):
                at = replies
                for step in path[:-1]:
                    at = at[step]
                at[path[-1]] = value
            return change
        for name, change in {
            "gas": edit([0, "gasUsed"], 21001), "success": edit([0, "success"], False), "success as int": edit([0, "success"], 1),
            "output": edit([0, "output"], "0x00"), "log": edit([0, "logs"], [{"address": T, "topics": [], "data": "0x"}]),
            "balance": edit([0, "post", T, "balance"], "0x06"), "nonce": edit([0, "post", S, "nonce"], "0x02"),
            "slot": edit([0, "post", T, "storage"], {"0x01": "0x01"}), "code": edit([0, "post", T, "code"], "0x00"),
            "id": edit([0, "id"], "b"), "status": edit([0, "status"], "invalid"), "sequence gas": edit([1, "gasUsed"], 21001),
            "missing account": lambda r: r[0]["post"].pop(T), "extra account": edit([0, "post", "0x" + "44" * 20], account(0)),
            "missing reply": lambda r: r.pop(0), "missing timing row": lambda r: r.pop(),
        }.items():
            rows, witness, replies = sample()
            change(replies)
            with self.subTest(name), self.assertRaises(agree.Mismatch):
                agree.compare(rows, witness, replies)

    def test_a_wrong_witness_is_refused(self):
        for key, value in {"stateRoot": "0x" + "00" * 32, "receiptsRoot": "0x" + "00" * 32, "gasLimitSum": 99999,
                           "blockGasLimit": 99999, "logsBloom": "0x" + "01" * 256, "gasUsed": 1}.items():
            rows, witness, replies = sample()
            witness[-1][key] = value
            with self.subTest(key), self.assertRaises(agree.Mismatch):
                agree.compare(rows, witness, replies)

    def test_fee_accounting_does_not_trust_the_witness(self):
        rows, witness, replies = sample()
        for side in (witness, replies):
            side[0]["post"][M] = account(42001)
        witness[0]["stateRoot"] = witness[-1]["stateRoot"] = agree.hexed(agree.roots.state_root(replies[0]["post"]))
        with self.assertRaisesRegex(agree.Mismatch, "burn"):
            agree.compare(rows, witness, replies)


if __name__ == "__main__":
    unittest.main()
