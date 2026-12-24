"""Issue 30 gate: signed transactions with nested calls through the real decoder, sender recovery and Blood engine.

Set TX_DECODE and BEVM_TX as for test_state_exec. STATE_REFERENCE adds a complete comparison with pinned REVM, and
OSAKA_CASES a comparison of the extracted sample with the state that the EELS fixtures publish.
Expected values are worked by hand from the EIPs. The transactions are synthetic,
signed with public toy keys by adapters/tx/make_vectors.py. Only the OSAKA_CASES sample is independently published.
"""
import json
from pathlib import Path
import unittest

from tests.test_state_exec import (DECODER, ENGINE, LIBRARIES, MINER, REFERENCE, SAMPLE, TARGET, VECTORS, account, blood,
                                   case, plain, run)

CHILD, GRANDCHILD = "0x" + "22" * 20, "0x" + "33" * 20
# SSTORE(1, 0) and LOG0 of nothing. CALL the child with all gas and value 1, output to 0..32. Return that and the flag.
OUTER = "0x5f600155" "5f5fa0" "60205f5f5f6001" "73" + "22" * 20 + "5af1" "602052" "60405ff3"
CLEAR_AND_LOG = "5f5f55" "5f5fa0"  # SSTORE(0, 0) and LOG0 of nothing.
# Ends with the 32-byte 0xaa as output, by the opcode that is appended.
WORK = "0x" + CLEAR_AND_LOG + "60aa5f52" "60205f"
REVERTS, RETURNS = WORK + "fd", WORK + "f3"
FIVE = {"0x00": "0x05"}
LOG = lambda address: {"address": address, "topics": [], "data": "0x"}
WORD = lambda n: f"{n:064x}"


def nested(child, **more):
    """The type 1 vector: 60000 gas at price 9 with tip 2, value 5, nonce 1, and slot 1 of TARGET on the access list."""
    row = case("access list", 1, account("0x01", "0x00", OUTER, {"0x01": "0x05"}))
    row["pre"].update({CHILD: account("0x01", "0x00", child, FIVE), **more})
    return row


def settle(reply):
    """A refusal has no post state to normalise."""
    return plain(reply) if "post" in reply else reply


@unittest.skipUnless(LIBRARIES and DECODER and ENGINE, "Set TX_DECODE and BEVM_TX, and see adapters/tx/README.md")
class ExecutionGate(unittest.TestCase):
    maxDiff = None

    def check(self, row, **want):
        reply = settle(blood([row])[0])
        self.assertEqual(reply, {"id": row["id"], "status": "accepted", "success": True, **want})
        if REFERENCE:
            self.assertEqual(reply, settle(run([REFERENCE], [row])[0]))

    def test_reverting_child_leaves_no_state_log_or_refund(self):
        # Intrinsic 21000 + 2400 + 1900 = 25300. Outer: 2905 + 379, CALL 17 + 3 (memory) + 2600 + 9000, then 9 + 5.
        # Child: 2 + 2 + 2100 + 2900, 379, 11, 5 = 5399, less the 2300 stipend the outer frame does not pay.
        # 43317 in all. Only the outer refund of 4800 counts: 38517. A leaked child refund would give 34654.
        # 1000000 - 38517 * 9 - 5 = 653342, and the tip is 38517 * 2.
        self.check(nested(REVERTS), gasUsed=38517,
                   output="0x" + WORD(0xaa) + WORD(0), logs=[LOG(TARGET)], post={
                       VECTORS["access list"]["sender"]: (2, 653342, "0x", {}), TARGET: (1, 5, OUTER, {}),
                       CHILD: (1, 0, REVERTS, {0: 5}), MINER: (0, 77034, "0x", {})})

    def test_returning_child_keeps_state_log_and_refund(self):
        # The control: one opcode differs, so the same 43317 gas. The refund of 9600 is capped at 43317 // 5 = 8663.
        # 34654 at price 9: 1000000 - 311886 - 5 = 688109, and the tip is 69308.
        self.check(nested(RETURNS), gasUsed=34654,
                   output="0x" + WORD(0xaa) + WORD(1), logs=[LOG(TARGET), LOG(CHILD)], post={
                       VECTORS["access list"]["sender"]: (2, 688109, "0x", {}), TARGET: (1, 4, OUTER, {}),
                       CHILD: (1, 1, RETURNS, {}), MINER: (0, 69308, "0x", {})})

    def test_reverting_child_undoes_a_grandchild_that_succeeded(self):
        # Grandchild: 5004 + 379 = 5383. Child: 10 + 3 + 2 + 2600 for the CALL and 4 to revert, 2619.
        # 25300 + 2905 + 379 + 11620 + 14 + 5383 + 2619 - 2300 = 45920, less the outer 4800 is 41120.
        # 1000000 - 41120 * 9 - 5 = 629915, and the tip is 82240.
        child, grandchild = "0x5f5f5f5f5f73" + "33" * 20 + "5af1" "5f5ffd", "0x" + CLEAR_AND_LOG + "00"
        self.check(nested(child, **{GRANDCHILD: account("0x01", "0x00", grandchild, FIVE)}), gasUsed=41120,
                   output="0x" + WORD(0) * 2, logs=[LOG(TARGET)], post={
                       VECTORS["access list"]["sender"]: (2, 629915, "0x", {}), TARGET: (1, 5, OUTER, {}),
                       CHILD: (1, 0, child, {0: 5}), GRANDCHILD: (1, 0, grandchild, {0: 5}),
                       MINER: (0, 82240, "0x", {})})

    def test_signed_transfer(self):
        # Price 7 + 1. 1000000 - 21000 * 8 - 5 = 831995, and the tip is 21000 * 1.
        self.check(case("dynamic fee", 2), gasUsed=21000, output="0x", logs=[], post={
            VECTORS["dynamic fee"]["sender"]: (3, 831995, "0x", {}), TARGET: (0, 5, "0x", {}), MINER: (0, 21000, "0x", {})})

    def test_wrong_nonce_returns_no_state_and_does_not_affect_its_neighbours(self):
        """The refusals surround an accepted run of the same bytes. Each reply is complete, so none carries a post state."""
        rows = [case("dynamic fee", nonce) for nonce in (3, 2, 1)]
        for row, name in zip(rows, ("low", "good", "high")):
            row["id"] = name
        low, good, high = blood(rows)
        self.assertEqual(low, {"id": "low", "status": "invalid", "reason": "NONCE_MISMATCH_TOO_LOW"})
        self.assertEqual(high, {"id": "high", "status": "invalid", "reason": "NONCE_MISMATCH_TOO_HIGH"})
        self.assertEqual(good, blood([rows[1]])[0])
        self.assertEqual((good["status"], plain(good)["post"][VECTORS["dynamic fee"]["sender"]]),
                         ("accepted", (3, 831995, "0x", {})))
        if REFERENCE:
            theirs = run([REFERENCE], rows)  # REVM words its reasons differently.
            self.assertEqual([r["status"] for r in theirs], ["invalid", "accepted", "invalid"])
            self.assertEqual(plain(good), plain(theirs[1]))

    @unittest.skipUnless(SAMPLE, "Set OSAKA_CASES")
    def test_sample_equals_the_eels_fixtures(self):
        """Three cases make nested calls. The one contract creation is a known gap. Fixtures do not publish output."""
        rows, oracle = ([json.loads(line) for line in (Path(SAMPLE) / name).read_text().splitlines()]
                        for name in ("inputs.jsonl", "oracle.jsonl"))
        self.assertEqual(len(rows), 20)
        gaps = []
        for row, reply, want in zip(rows, blood(rows), oracle, strict=True):
            if reply["status"] == "unsupported":
                gaps.append(reply)
                continue
            with self.subTest(row["id"]):
                self.assertEqual((reply["id"], reply["status"]), (want["id"], "invalid" if want["exception"] else "accepted"), reply)
                if want["exception"]:
                    self.assertEqual(set(reply), {"id", "status", "reason"})
                    continue
                keys = ("success", "gasUsed", "logs", "post")
                self.assertEqual({k: plain(reply)[k] for k in keys}, {k: plain(want)[k] for k in keys})
        self.assertEqual(gaps, [{"id": "032a04587b0b16cf", "status": "unsupported", "reason": "contract creation"}])


if __name__ == "__main__":
    unittest.main()
