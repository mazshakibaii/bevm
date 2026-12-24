"""Fixture and checker tests: PYEVM_PYTHON=VENV/bin/python python3 -B experiments/workloads/fixtures/test_fixtures.py

PYEVM_PYTHON has experiments/dvp/requirements.txt installed. Without it the tests that need replies are skipped.
"""
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check
import generate

PYEVM = os.environ.get("PYEVM_PYTHON")
CASES = {"eth": 1, "transfer": 1, "swap": 1, "block": 256}
GAS = json.loads((HERE / "gas.json").read_text())


def script(name, *args, python=sys.executable, stdin=None):
    return subprocess.run([python, "-B", HERE / name, *args], input=stdin, text=True, capture_output=True, timeout=120)


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.dir = Path(temp.name)
        generate.main(cls.dir)
        cls.text = {c: (cls.dir / f"{c}.jsonl").read_text() for c in CASES}
        cls.lines = {c: [json.loads(x) for x in t.splitlines()] for c, t in cls.text.items()}
        cls.replies = {}
        if PYEVM:
            for c in CASES:
                done = script("pyevm.py", str(cls.dir), c, python=PYEVM)
                assert done.returncode == 0, done.stderr
                cls.replies[c] = [json.loads(x) for x in done.stdout.splitlines()]

    def test_source_matches_the_artifact(self):
        source = (HERE / "contracts/Workload.sol").read_bytes()
        artifact = json.loads((HERE / "artifacts.json").read_text())
        self.assertEqual(hashlib.sha256(source).hexdigest(), artifact["sourceSha256"])
        self.assertTrue(source.startswith(b"// SPDX-License-Identifier: UNLICENSED\n"))

    def test_generation_is_deterministic(self):
        with tempfile.TemporaryDirectory() as other:
            self.assertEqual(script("generate.py", other).returncode, 0)
            self.assertEqual({c: (Path(other) / f"{c}.jsonl").read_text() for c in CASES}, self.text)

    def test_shape_and_block_mix(self):
        for c, count in CASES.items():
            self.assertEqual(len(self.lines[c]), count)
            self.assertEqual(len({x["id"] for x in self.lines[c]}), count)
        block = self.lines["block"]
        self.assertEqual(Counter(x["id"].split("-")[2] for x in block), {"eth": 64, "transfer": 128, "swap": 64})
        self.assertEqual(len({x["tx"]["sender"] for x in block}), 32)
        self.assertLessEqual(sum(int(x["tx"]["gasLimit"], 16) for x in block), 30_000_000)

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_gas_is_what_pyevm_used(self):
        self.assertEqual({c: [x["gasUsed"] for x in r] for c, r in self.replies.items()}, GAS)

    def test_every_block_transaction_starts_cold(self):
        """EIP-2929: warm addresses and slots end with their transaction, so position in the block cannot change gas.

        Every slot written goes from one nonzero value to another, apart from the pool lock, which each swap restores.
        So the gas left after call data (4 per zero byte, 16 per other) is one number per kind and swap direction.
        """
        def split(case):
            groups = {}
            for line, gas in zip(self.lines[case], GAS[case], strict=True):
                data, kind = bytes.fromhex(line["tx"]["data"][2:]), line["id"].split("-")[2]
                group = (kind, data[35] == 1) if kind == "swap" else (kind,)
                groups.setdefault(group, set()).add(gas - sum(16 if b else 4 for b in data))
            return groups

        block = split("block")
        self.assertEqual({k: len(v) for k, v in block.items()},
                         {("eth",): 1, ("transfer",): 1, ("swap", True): 1, ("swap", False): 1}, block)
        for case in ("eth", "transfer", "swap"):
            for group, gas in split(case).items():
                self.assertEqual(block[group], gas)

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_checker_accepts_pyevm_through_the_command_line(self):
        for c, replies in self.replies.items():
            done = script("check.py", str(self.dir), c, stdin="".join(json.dumps(x) + "\n" for x in replies))
            self.assertEqual(done.returncode, 0, done.stderr)

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_worked_values(self):
        # 1 ether - 21000 * 9 - 10**9 wei, and a tip of 21000 * 2.
        eth, (sender, to) = self.replies["eth"][0], generate.USER[:2]
        self.assertEqual({a: int(eth["post"][a]["balance"], 16) for a in (sender, to, generate.MINER)},
                         {sender: 10**18 - 189_000 - 10**9, to: 10**18 + 10**9, generate.MINER: 42_000})
        # floor(2e24 * 1e19 * 997 / (1e24 * 1000 + 1e19 * 997)), worked with bc.
        self.assertEqual(int(self.replies["swap"][0]["output"], 16), 19939801200182034185)

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_checker_rejects_changes(self):
        def quantity(x, key, by=1):
            x[key] = hex(int(x[key], 16) + by)

        sender, miner, token, pool = generate.USER[0], generate.MINER, generate.TOKENS[0], generate.POOL
        reserves = "0x" + check.word(2)
        edits = {
            "gasUsed": lambda r: r.update(gasUsed=r["gasUsed"] + 1),
            "success": lambda r: r.update(success=False),
            "status": lambda r: r.update(status="invalid"),
            "output": lambda r: r.update(output=r["output"] + "00"),
            "extra field": lambda r: r.update(elapsedNs=1),
            "sender balance": lambda r: quantity(r["post"][sender], "balance"),
            "sender nonce": lambda r: quantity(r["post"][sender], "nonce"),
            "fee recipient": lambda r: quantity(r["post"][miner], "balance"),
            "missing account": lambda r: r["post"].pop(miner),
            "code": lambda r: r["post"][token].update(code="0x00"),
            "token slot": lambda r: quantity(r["post"][token]["storage"], "0x" + check.word(check.entry(1, int(sender, 16)))),
            "reserves": lambda r: quantity(r["post"][pool]["storage"], reserves),
            "extra slot": lambda r: r["post"][pool]["storage"].update({"0x09": "0x01"}),
        }
        logs = {"missing log": lambda r: r["logs"].pop(), "log order": lambda r: r["logs"].reverse(),
                "log data": lambda r: r["logs"][0].update(data="0x" + "00" * 32)}
        for c in ("eth", "transfer", "swap"):
            for name, edit in {**edits, **(logs if c == "swap" else {})}.items():
                with self.subTest(case=c, edit=name):
                    replies = copy.deepcopy(self.replies[c])
                    edit(replies[0])
                    with self.assertRaises(check.Mismatch):
                        check.check(self.lines[c], replies, GAS[c])
        # gasUsed + 1 also fails at the command line, and when the fees are made consistent with it.
        replies = copy.deepcopy(self.replies["eth"])
        replies[0]["gasUsed"] += 1
        done = script("check.py", str(self.dir), "eth", stdin=json.dumps(replies[0]) + "\n")
        self.assertEqual((done.returncode, "gasUsed: got 21001, want 21000" in done.stderr), (1, True), done.stderr)
        quantity(replies[0]["post"][sender], "balance", -9)
        quantity(replies[0]["post"][miner], "balance", 2)
        with self.assertRaisesRegex(check.Mismatch, "gasUsed"):
            check.check(self.lines["eth"], replies, GAS["eth"])
        # A post without the ETH gas cost fails even though gasUsed is right.
        replies = copy.deepcopy(self.replies["eth"])
        quantity(replies[0]["post"][sender], "balance", 21_000 * 9)
        with self.assertRaisesRegex(check.Mismatch, "balance"):
            check.check(self.lines["eth"], replies, GAS["eth"])

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_checker_rejects_a_late_or_missing_block_reply(self):
        for name in ("last", "missing", "swapped"):
            replies = list(self.replies["block"])
            if name == "last":
                replies[-1] = dict(replies[-1], gasUsed=replies[-1]["gasUsed"] + 1)
            elif name == "missing":
                replies.pop()
            else:
                replies[8], replies[9] = replies[9], replies[8]
            with self.subTest(name), self.assertRaises(check.Mismatch):
                check.check(self.lines["block"], replies, GAS["block"])

    @unittest.skipUnless(PYEVM, "Set PYEVM_PYTHON")
    def test_approve_and_swap_guards(self):
        """Paths outside the timed cases, run on py-evm."""
        sender, spender = generate.USER[:2]
        line = self.lines["swap"][0]
        signature = "swapExactIn(bool,uint256,uint256,address,uint256)"
        amount = 10**19
        calls = {"approve": (generate.TOKENS[0], generate.call("approve(address,uint256)", spender, 5)),
                 "slippage": (generate.POOL, generate.call(signature, 1, amount, 2 * amount, sender, 2000)),
                 "expired": (generate.POOL, generate.call(signature, 1, amount, 1, sender, 999)),
                 "allowance": (generate.TOKENS[0], generate.call("transferFrom(address,address,uint256)", spender, sender, 1))}
        got = {}
        for name, (to, data) in calls.items():
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "x.jsonl").write_text(json.dumps({**line, "tx": {**line["tx"], "to": to, "data": data}}))
                done = script("pyevm.py", d, "x", python=PYEVM)
                self.assertEqual(done.returncode, 0, done.stderr)
                got[name] = json.loads(done.stdout)
        self.assertEqual({k: v["success"] for k, v in got.items()},
                         {"approve": True, "slippage": False, "expired": False, "allowance": False})
        slot = "0x" + check.word(check.entry(2, int(sender, 16), int(spender, 16)))
        self.assertEqual(got["approve"]["post"][generate.TOKENS[0]]["storage"][slot], "0x5")
        self.assertEqual(got["approve"]["logs"], [{
            "address": generate.TOKENS[0], "data": "0x" + check.word(5), "topics": [
                check.topic("Approval(address,address,uint256)"), *("0x" + check.word(int(a, 16)) for a in (sender, spender))]}])
        for name, error in (("slippage", "Slippage(uint256,uint256)"), ("expired", "Expired()"),
                            ("allowance", "InsufficientAllowance(address,uint256,uint256)")):
            self.assertEqual(got[name]["output"][:10], check.topic(error)[:10])


if __name__ == "__main__":
    unittest.main()
