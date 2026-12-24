"""Issue 24 end-to-end checks: signed bytes through the real decoder, sender recovery and Blood engine.

Set TX_DECODE and BEVM_TX to the binaries built from eth_tx.cli.main and bevm_tx.cli.main. Set STATE_REFERENCE to pinned
REVM to compare complete replies as well, and OSAKA_CASES to the extracted sample to do so for every sample case.
Expected values are worked by hand from the EIPs. The transactions were signed by libsecp256k1.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import unittest

from tests.test_tx import LIBRARIES, PYTHON

ROOT = Path(__file__).resolve().parents[1]
VECTORS = {v["name"]: v for v in json.loads((ROOT / "tests/test_tx_vectors.json").read_text())["valid"]}
DECODER, ENGINE, REFERENCE, SAMPLE = (os.environ.get(n) for n in ("TX_DECODE", "BEVM_TX", "STATE_REFERENCE", "OSAKA_CASES"))
MINER, TARGET = "0x" + "2a" * 20, "0x" + "11" * 20
# Base fee 7. Every vector used here offers at most 9.
ENV = {"currentCoinbase": MINER, "currentGasLimit": "0x07270e00", "currentNumber": "0x01", "currentTimestamp": "0x03e8",
       "currentRandom": "0x" + "00" * 32, "currentDifficulty": "0x00", "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"}
# 0x03, then a list whose first item is a list: the pooled form of a blob transaction, which no block contains.
WRAPPER = "0x03c4c0c0c0c0"
# LOG0 of nothing, SSTORE(0, CALLDATASIZE), then return the 32-byte CALLVALUE.
CONTRACT = "0x5f5fa0365f55345f5260205ff3"


def account(nonce, balance, code="0x", storage=None):
    return {"nonce": nonce, "balance": balance, "code": code, "storage": storage or {}}


def case(name, nonce, target=None, balance=1000000):
    pre = {VECTORS[name]["sender"]: account(hex(nonce), hex(balance))}
    if target:
        pre[TARGET] = target
    return {"id": name, "fork": "Osaka", "env": ENV, "pre": pre, "txbytes": VECTORS[name]["txbytes"]}


def run(command, rows):
    text = "".join(json.dumps(r) + "\n" for r in rows)
    done = subprocess.run(command, input=text, text=True, capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in done.stdout.splitlines()]


def blood(rows):
    return run([PYTHON, "-B", ROOT / "adapters/state/blood.py", "--decoder", shlex.quote(str(Path(DECODER).resolve())),
                "--engine", shlex.quote(str(Path(ENGINE).resolve()))], rows)


def plain(reply):
    """Integers for quantities and no zero slots, so spelling does not matter."""
    post = {a.lower(): (int(x["nonce"], 16), int(x["balance"], 16), x["code"].lower(),
                        {int(k, 16): int(v, 16) for k, v in x["storage"].items() if int(v, 16)}) for a, x in reply["post"].items()}
    return {**reply, "post": post}


@unittest.skipUnless(LIBRARIES and DECODER and ENGINE, "Set TX_DECODE and BEVM_TX, and see adapters/tx/README.md")
class SignedTransactions(unittest.TestCase):
    def check(self, row, **want):
        reply = blood([row])[0]
        self.assertEqual({k: plain(reply)[k] if k == "post" else reply.get(k) for k in want}, want, reply)
        if REFERENCE:
            self.assertEqual(plain(reply), plain(run([REFERENCE], [row])[0]))

    def test_type_2_transfer(self):
        # Price 7 + 1. 1000000 - 21000 * 8 - 5 = 831995, and the tip is 21000 * 1.
        self.check(case("dynamic fee", 2), status="accepted", success=True, gasUsed=21000, output="0x", logs=[], post={
            VECTORS["dynamic fee"]["sender"]: (3, 831995, "0x", {}), TARGET: (0, 5, "0x", {}), MINER: (0, 21000, "0x", {})})

    def test_legacy_call_writes_logs_and_returns(self):
        # Intrinsic 21000 + 4 + 2 * 16 = 21036. Frame: 2 + 2 + 375, 2 + 2 + 22100, 2 + 2 + 3 + 3 (memory), 3 + 2 = 22498.
        # Total 43534 at price 9. 1000000 - 391806 - 7 = 608187, and the tip is 2 each.
        self.check(case("legacy EIP-155 call data", 0, account("0x01", "0x00", CONTRACT)),
                   status="accepted", success=True, gasUsed=43534, output="0x" + "00" * 31 + "07",
                   logs=[{"address": TARGET, "topics": [], "data": "0x"}], post={
                       VECTORS["legacy EIP-155 call data"]["sender"]: (1, 608187, "0x", {}),
                       TARGET: (1, 7, CONTRACT, {0: 3}), MINER: (0, 87068, "0x", {})})

    def test_type_1_clears_a_warm_slot_for_a_refund(self):
        # The list costs 2400 + 1900, so intrinsic is 25300. SSTORE(1, 0) over 5 on a warm slot: 2 + 3 + 2900.
        # 28205 less the EIP-3529 refund of 4800 is 23405 at price 9. 1000000 - 210645 - 5 = 789350, and the tip is 2 each.
        code = "0x5f600155"
        self.check(case("access list", 1, account("0x01", "0x00", code, {"0x01": "0x05"})),
                   status="accepted", success=True, gasUsed=23405, output="0x", logs=[], post={
                       VECTORS["access list"]["sender"]: (2, 789350, "0x", {}),
                       TARGET: (1, 5, code, {}), MINER: (0, 46810, "0x", {})})

    def test_a_reverting_child_and_a_successful_one(self):
        # LOG0, CALL bad with value 3, CALL good, then return both flags, good first. The children do SSTORE(0, 1) over 5
        # and LOG0, then REVERT or STOP.
        # Caller: 379 + (16 + 2600 + 9000 - 2300 stipend) + (15 + 2600) + 22. Children: 5005 + 379 + 4 and 5005 + 379.
        # Total 23104 + 21036 = 44140 at price 9. 1000000 - 397260 - 7 = 602733, and the tip is 2 each.
        bad, good = "0x" + "22" * 20, "0x" + "33" * 20
        reverts, stops = "0x60015f555f5fa05f5ffd", "0x60015f555f5fa000"
        code = f"0x5f5fa05f5f5f5f600373{bad[2:]}5af15f5f5f5f5f73{good[2:]}5af15f5260205260405ff3"
        row = case("legacy EIP-155 call data", 0, account("0x01", "0x00", code))
        row["pre"][bad] = account("0x01", "0x00", reverts, {"0x00": "0x05"})
        row["pre"][good] = account("0x01", "0x00", stops, {"0x00": "0x05"})
        self.check(row, status="accepted", success=True, gasUsed=44140, output="0x" + "00" * 31 + "01" + "00" * 32,
                   logs=[{"address": a, "topics": [], "data": "0x"} for a in (TARGET, good)], post={
                       VECTORS["legacy EIP-155 call data"]["sender"]: (1, 602733, "0x", {}), TARGET: (1, 7, code, {}),
                       bad: (1, 0, reverts, {0: 5}), good: (1, 0, stops, {0: 1}), MINER: (0, 88280, "0x", {})})

    def test_refusals_carry_no_state(self):
        rows = [case("dynamic fee", 3), case("dynamic fee", 1), case("dynamic fee", 2, balance=189004),
                case("legacy pre-155 create", 3), dict(case("blob", 0), txbytes=WRAPPER),
                # CALL to precompile 1, with 28964 gas for the frame.
                case("legacy EIP-155 call data", 0, account("0x01", "0x00", "0x5f5f5f5f5f60015af1"))]
        for n, row in enumerate(rows):
            row["id"] = str(n)
        self.assertEqual(blood(rows), [{"id": str(n), "status": s, "reason": r} for n, (s, r) in enumerate([
            ("invalid", "NONCE_MISMATCH_TOO_LOW"), ("invalid", "NONCE_MISMATCH_TOO_HIGH"),
            # 21000 * 9 + 5 = 189005
            ("invalid", "INSUFFICIENT_ACCOUNT_FUNDS"), ("unsupported", "contract creation"),
            ("unsupported", "type 3 network wrapper with blobs"),
            ("unsupported", "opcode 0xf1")])])

    @unittest.skipUnless(REFERENCE and SAMPLE, "Set STATE_REFERENCE and OSAKA_CASES")
    def test_sample_replies_equal_revm(self):
        """Includes output, which the fixtures do not publish."""
        rows = [json.loads(line) for line in (Path(SAMPLE) / "inputs.jsonl").read_text().splitlines()]
        pairs = list(zip(blood(rows), run([REFERENCE], rows), strict=True))
        accepted = [(b, r) for b, r in pairs if b["status"] == "accepted"]
        for b, r in accepted:
            with self.subTest(b["id"]):
                self.assertEqual(plain(b), plain(r))
        self.assertEqual([(b["status"], r["status"]) for b, r in pairs if b["status"] != "accepted"],
                         [("unsupported", "accepted")] + [("invalid", "invalid")] * 8)
        self.assertEqual(len(accepted), 11)


if __name__ == "__main__":
    unittest.main()
