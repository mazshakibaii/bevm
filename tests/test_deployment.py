"""Issue 34 creation transactions: signed bytes through the real decoder, sender recovery and Blood engine.

Set TX_DECODE and BEVM_TX as for tests/test_state_exec.py. Set STATE_REFERENCE to pinned REVM to compare complete replies.
Gas and balances are worked by hand from EIPs 2, 170, 684, 3541, 3860 and 7623. The key is the public synthetic key 1.
"""
import json
import subprocess
import unittest

from tests.test_state_exec import DECODER, ENGINE, ENV, LIBRARIES, MINER, REFERENCE, account, blood, plain, run
from tests.test_tx import PYTHON

SENDER = "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"
# keccak(rlp([SENDER, 3])) from the independent rlp and eth_hash packages.
CREATED = "0x51a240271ab8ab9f9a21c82d9a85396b704e164d"
SIGN = """
import json, sys, rlp
from eth_hash.auto import keccak
from eth_keys import keys
gas, value, data = json.load(sys.stdin)
fields = [3, 9, gas, b"", value, bytes.fromhex(data)]
s = keys.PrivateKey((1).to_bytes(32, "big")).sign_msg_hash(keccak(rlp.encode(fields)))
print("0x" + rlp.encode(fields + [27 + s.v, s.r, s.s]).hex())
"""


def creation(init, gas=60000, value=5, created=None):
    """A legacy creation with nonce 3 and price 9, which is a tip of 2."""
    done = subprocess.run([PYTHON, "-c", SIGN], input=json.dumps([gas, value, init]), text=True, capture_output=True, check=True)
    pre = {SENDER: account("0x03", hex(10**9))}
    if created:
        pre[CREATED] = created
    return {"id": "creation", "fork": "Osaka", "env": ENV, "pre": pre, "txbytes": done.stdout.strip()}


@unittest.skipUnless(LIBRARIES and DECODER and ENGINE, "Set TX_DECODE and BEVM_TX, and see adapters/tx/README.md")
class SignedCreations(unittest.TestCase):
    def check(self, row, gas, success=True, output="0x", value=0, created=None):
        reply = blood([row])[0]
        post = {SENDER: (4, 10**9 - 9 * gas - value, "0x", {}), MINER: (0, 2 * gas, "0x", {})}
        if created:
            post[CREATED] = created
        want = {"status": "accepted", "success": success, "gasUsed": gas, "output": output, "logs": [], "post": post}
        self.assertEqual({k: plain(reply)[k] if k == "post" else reply.get(k) for k in want}, want, reply)
        if REFERENCE:
            self.assertEqual(plain(reply), plain(run([REFERENCE], [row])[0]))

    def test_deploys_the_returned_code(self):
        # SSTORE(0, 1), then return one zero byte. Data: 8 * 16 + 4 for its one zero byte. 21000 + 132 + 32000 + 2 = 53134.
        # Frame: 3 + 2 + 22100, 3 + 2 + 3 (memory). Deposit 200. Total 75447.
        self.check(creation("60015f5560015ff300", 90000), 75447, output="0x00", value=5, created=(1, 5, "0x00", {0: 1}))

    def test_a_balance_alone_is_no_collision(self):
        # STOP leaves empty code: 21000 + 4 + 32000 + 2.
        self.check(creation("00", created=account("0x00", "0x07")), 53006, value=5, created=(1, 12, "0x", {}))

    def test_a_collision_spends_all_the_gas(self):
        self.check(creation("00", created=account("0x01", "0x07")), 60000, success=False, created=(1, 7, "0x", {}))
        self.check(creation("00", created=account("0x00", "0x07", "0x00")), 60000, success=False, created=(0, 7, "0x00", {}))

    def test_a_revert_returns_its_output_and_the_value(self):
        # Revert with one zero byte: 21000 + 64 + 32000 + 2, then 3 + 2 + 3.
        self.check(creation("60015ffd"), 53074, success=False, output="0x00")

    def test_a_refused_deposit_spends_all_the_gas(self):
        # Code 0xef, then code of 24577 bytes, then one gas too little for one byte (53066 + 8 + 200 = 53274).
        self.check(creation("60ef5f5360015ff3"), 60000, success=False)
        self.check(creation("6160015ff3", 6000000), 6000000, success=False)
        self.check(creation("60015ff3", 53273), 53273, success=False)

    def test_init_code_that_destroys_itself_leaves_no_account(self):
        # ADDRESS SELFDESTRUCT burns the 5 (EIP-6780). 21000 + 32 + 32000 + 2, then 2 + 5000 for a warm, live beneficiary.
        self.check(creation("30ff"), 58036, value=5)

    def test_init_code_creates_a_child_that_destroys_itself(self):
        # MSTORE(0, 0x30ff), CREATE(1, 30, 2), STOP. 21000 + 12 * 16 + 4 + 32000 + 2 = 53198.
        # Frame: 3 + 2 + 3 + 3 (memory), 3 * 3, 32000 + 2, and 5002 in the child. The child burns 1.
        self.check(creation("6130ff5f526002601e6001f000", 100000), 90222, value=5, created=(2, 4, "0x", {}))

    def test_init_code_size_limit(self):
        # 49152 zero bytes stop at once. 21000 + 196608 + 32000 + 3072 = 252680 is below the floor of 21000 + 491520.
        self.check(creation("00" * 49152, 600000), 512520, value=5, created=(1, 5, "0x", {}))
        row = creation("00" * 49153, 600000)
        self.assertEqual(blood([row]), [{"id": "creation", "status": "invalid", "reason": "INITCODE_SIZE_EXCEEDED"}])
        if REFERENCE:
            self.assertEqual(run([REFERENCE], [row])[0]["status"], "invalid")


if __name__ == "__main__":
    unittest.main()
