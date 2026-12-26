"""Issue 30: EIP-161 removes an existing empty account that a kept frame touched, and only that one.

Uses the variables of tests/test_state_exec.py, plus ETH_TRIE for the binary built from eth_trie_cli.cli.main. Gas and post states
are worked by hand. Pinned REVM checks each reply, and the pinned Python trie turns the hand-made state into a root.
Mainnet has no empty accounts left. The pinned EELS Osaka code tracks no touches, so it is no reference for these cases.
"""
import os
from pathlib import Path
import sys
import unittest

from tests.test_state_exec import DECODER, ENGINE, LIBRARIES, MINER, REFERENCE, ROOT, TARGET, VECTORS, account, blood, case, plain, run

ETH_TRIE, ROOT_PYTHON = os.environ.get("ETH_TRIE"), os.environ.get("ROOT_PYTHON", sys.executable)
NAME = "legacy EIP-155 call data"
EMPTY, BYSTANDER, CHILD, INNER = ("0x" + byte * 20 for byte in ("44", "55", "66", "77"))
CALL, CALLCODE, DELEGATECALL, STATICCALL = "f1", "f2", "f4", "fa"
REVERT = "5f5ffd"


def invoke(op, address):
    """A cold call with no data costs 2615 for CALL and CALLCODE and 2613 for the others, before the callee runs."""
    return "5f" * (4 if op in (DELEGATECALL, STATICCALL) else 5) + "73" + address[2:] + "5a" + op


@unittest.skipUnless(LIBRARIES and DECODER and ENGINE, "Set TX_DECODE and BEVM_TX, and see adapters/tx/README.md")
class TouchedAccounts(unittest.TestCase):
    def check(self, code, gas, stays, success=True, child="", inner="", present=True):
        """`stays` is whether the account is still there. The price is 9, the tip 2, the value 7."""
        codes = {TARGET: "0x" + code, CHILD: "0x" + child, INNER: "0x" + inner}
        row = case(NAME, 0)
        for address, text in codes.items():
            row["pre"][address] = account("0x01", "0x00", text)
        row["pre"][BYSTANDER] = account("0x00", "0x00")
        if present:
            row["pre"][EMPTY] = account("0x00", "0x00")
        sent = 7 if success else 0
        want = {address: (1, 0, text, {}) for address, text in codes.items()}
        want[VECTORS[NAME]["sender"]] = (1, 1000000 - 9 * gas - sent, "0x", {})
        want[TARGET] = (1, sent, codes[TARGET], {})
        want[MINER] = (0, 2 * gas, "0x", {})
        want[BYSTANDER] = (0, 0, "0x", {})
        if stays:
            want[EMPTY] = (0, 0, "0x", {})
        if REFERENCE:
            revm = plain(run([REFERENCE], [row])[0])
            self.assertEqual((revm["status"], revm["success"], revm["gasUsed"], revm["post"]), ("accepted", success, gas, want), "REVM")
        reply = blood([row])[0]
        got = plain(reply)
        self.assertEqual((got["status"], got["success"], got["gasUsed"], got["post"]), ("accepted", success, gas, want), "Blood")
        if REFERENCE:
            self.assertEqual(got, revm)
        if ETH_TRIE:
            post = {a: account(hex(n), hex(b), c) for a, (n, b, c, _) in want.items()}
            expected = run([ROOT_PYTHON, "-B", ROOT / "adapters/state/roots.py"], [{"id": NAME, "post": post, "logs": []}])[0]
            root = run([ETH_TRIE], [{"id": NAME, "post": reply["post"], "logs": reply["logs"]}])[0]
            self.assertEqual(root["stateRoot"], expected["stateRoot"])

    def test_call_and_staticcall_remove_it(self):
        # Intrinsic 21036, then the call.
        self.check(invoke(CALL, EMPTY), 23651, False)
        self.check(invoke(STATICCALL, EMPTY), 23649, False)

    def test_callcode_and_delegatecall_do_not_touch_the_code_account(self):
        self.check(invoke(CALLCODE, EMPTY), 23651, True)
        self.check(invoke(DELEGATECALL, EMPTY), 23649, True)

    def test_an_absent_account_stays_absent(self):
        self.check(invoke(CALL, EMPTY), 23651, False, present=False)

    def test_a_reverted_root_keeps_it(self):
        self.check(invoke(CALL, EMPTY) + REVERT, 23655, True, success=False)
        # An exceptional halt spends the whole limit.
        self.check(invoke(CALL, EMPTY) + "fe", 50000, True, success=False)

    def test_a_kept_child_removes_it(self):
        self.check(invoke(CALL, CHILD), 26266, False, child=invoke(CALL, EMPTY))
        # Inside a static frame as well.
        self.check(invoke(STATICCALL, CHILD), 26264, False, child=invoke(CALL, EMPTY))

    def test_a_reverted_child_keeps_it(self):
        self.check(invoke(CALL, CHILD), 26270, True, child=invoke(CALL, EMPTY) + REVERT)
        # The frame that touched it was kept, its caller was not.
        self.check(invoke(CALL, CHILD), 28885, True, child=invoke(CALL, INNER) + REVERT, inner=invoke(CALL, EMPTY))

    def test_a_touch_outside_the_reverted_child_counts(self):
        # The revert also makes the account cold again, so the second call costs 2615.
        self.check(invoke(CALL, CHILD) + invoke(CALL, EMPTY), 28885, False, child=invoke(CALL, EMPTY) + REVERT)
        # Touched first, warm in the child: 115 there.
        self.check(invoke(CALL, EMPTY) + invoke(CALL, CHILD), 26385, False, child=invoke(CALL, EMPTY) + REVERT)


if __name__ == "__main__":
    unittest.main()
