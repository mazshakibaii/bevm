"""Issue 36 checks for types 3 and 4: authority recovery, then signed bytes through the real decoder and Blood engine.

tests/typed_vectors.json holds tuples and transactions signed by libsecp256k1, see tests/typed_vectors.py. The end-to-end
checks need TX_DECODE and BEVM_TX, and compare with pinned REVM if STATE_REFERENCE is set. Gas and balances are worked by
hand from EIP-4844 and EIP-7702.
"""
import json
from pathlib import Path
import subprocess
import unittest

from tests.test_state_exec import DECODER, ENGINE, ENV, MINER, REFERENCE, ROOT, TARGET, VECTORS, account, blood, plain, run
from tests.test_tx import LIBRARIES, PYTHON

TYPED = json.loads(Path(__file__).with_name("typed_vectors.json").read_text())
SENDER, SIGNER = VECTORS["set code"]["sender"], TYPED["good"]["authority"]
DELEGATE = "0x" + "22" * 20
DESIGNATOR = "0xef0100" + "22" * 20
RECOVER = """
import json, sys
import oracle
for row in json.load(sys.stdin):
    print(json.dumps(oracle.recover_authority([oracle.unhex(x) for x in row])))
"""


@unittest.skipUnless(LIBRARIES, "TX_PYTHON lacks adapters/tx/requirements.txt")
class Recovery(unittest.TestCase):
    def test_authorities_match_libsecp256k1(self):
        rows = {name: v for name, v in TYPED.items() if "tuple" in v}
        done = subprocess.run([PYTHON, "-B", "-c", RECOVER], input=json.dumps([v["tuple"] for v in rows.values()]),
                              text=True, capture_output=True, cwd=ROOT / "adapters/tx", env={"PYTHONPATH": "."})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(dict(zip(rows, map(json.loads, done.stdout.splitlines()), strict=True)),
                         {name: v["authority"] for name, v in rows.items()})


def typed(txbytes, balance=1000000, env=None, **pre):
    return {"id": "t", "fork": "Osaka", "env": {**ENV, **(env or {})}, "txbytes": txbytes,
            "pre": {SENDER: account("0x00", hex(balance)), **pre}}


@unittest.skipUnless(LIBRARIES and DECODER and ENGINE, "Set TX_DECODE and BEVM_TX, and see adapters/tx/README.md")
class TypedTransactions(unittest.TestCase):
    def check(self, row, gas, post):
        reply = blood([row])[0]
        self.assertEqual((reply["status"], reply.get("success"), reply.get("gasUsed")), ("accepted", True, gas), reply)
        self.assertEqual(plain(reply)["post"], post)
        if REFERENCE:
            self.assertEqual(plain(reply), plain(run([REFERENCE], [row])[0]))

    def check_skipped(self, name, **pre):
        # 21000 + 25000 at price 8 and no refund: 1000000 - 368000 = 632000. The tip is 1.
        row = typed(TYPED[name]["txbytes"], **pre)
        kept = {a: x for a, x in plain({"post": row["pre"]})["post"].items() if a != SENDER}
        self.check(row, 46000, {SENDER: (1, 632000, "0x", {}), MINER: (0, 46000, "0x", {}), **kept})

    def test_blob_transaction_pays_for_its_blob_and_sees_the_hash(self):
        # SSTORE(0, BLOBHASH(0)): 2 + 3 + 2 + 22100, so 43107 at price 8, and 131072 wei of blob gas at price 1.
        # 2000000 - 344856 - 131072 = 1524072.
        code = "0x5f495f55"
        self.check(typed(VECTORS["blob"]["txbytes"], 2000000, **{TARGET: account("0x01", "0x00", code)}), 43107, {
            SENDER: (1, 1524072, "0x", {}), TARGET: (1, 0, code, {0: 1 << 248}), MINER: (0, 43107, "0x", {})})

    def test_blob_refusals(self):
        # 100000 * 9 + 131072 * 1 = 1031072. The price is e to the power excess / 5007716, so 2 at an exponent of 1.
        rows = [typed(VECTORS["blob"]["txbytes"], 1031071),
                typed(VECTORS["blob"]["txbytes"], 2000000, {"currentExcessBlobGas": hex(5007716)})]
        for n, row in enumerate(rows):
            row["id"] = str(n)
        self.assertEqual(blood(rows), [{"id": "0", "status": "invalid", "reason": "INSUFFICIENT_ACCOUNT_FUNDS"},
                                       {"id": "1", "status": "invalid", "reason": "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS"}])

    def test_a_tuple_delegates_an_existing_account(self):
        # 46000 less a refund of min(12500, 46000 / 5 = 9200) is 36800. 1000000 - 294400 = 705600.
        for name in ("good", "any chain"):
            with self.subTest(name):
                self.check(typed(TYPED[name]["txbytes"], **{SIGNER: account("0x00", "0x01")}), 36800, {
                    SENDER: (1, 705600, "0x", {}), SIGNER: (1, 1, DESIGNATOR, {}), MINER: (0, 36800, "0x", {})})

    def test_the_zero_address_clears_a_delegation(self):
        self.check(typed(TYPED["clear"]["txbytes"], **{SIGNER: account("0x00", "0x01", DESIGNATOR)}), 36800, {
            SENDER: (1, 705600, "0x", {}), SIGNER: (1, 1, "0x", {}), MINER: (0, 36800, "0x", {})})

    def test_a_target_runs_the_code_it_delegates_to_in_the_same_transaction(self):
        # SSTORE(0, 1) in the signer's storage: 3 + 2 + 22100, so 68105 less 12500 is 55605. 1000000 - 444840 = 555160.
        code = "0x60015f55"
        row = typed(TYPED["runs its code"]["txbytes"], **{SIGNER: account("0x00", "0x01"), DELEGATE: account("0x01", "0x00", code)})
        self.check(row, 55605, {SENDER: (1, 555160, "0x", {}), SIGNER: (1, 1, DESIGNATOR, {0: 1}),
                                DELEGATE: (1, 0, code, {}), MINER: (0, 55605, "0x", {})})

    def test_bad_tuples_are_skipped_and_still_charged(self):
        signer = {SIGNER: account("0x00", "0x01")}
        for name in ("other chain", "wrong nonce", "parity 2", "parity 27", "high s", "zero r", "zero s", "r is the order",
                     "r is no x coordinate", "infinity"):
            with self.subTest(name):
                self.check_skipped(name, **signer)

    def test_an_authority_with_real_code_is_skipped(self):
        self.check_skipped("good", **{SIGNER: account("0x00", "0x01", "0x00")})

    def test_a_flipped_parity_never_delegates_the_signer(self):
        # It names another account, which is absent, so that one is created without a refund.
        self.check(typed(TYPED["flipped parity"]["txbytes"], **{SIGNER: account("0x00", "0x01")}), 46000, {
            SENDER: (1, 632000, "0x", {}), SIGNER: (0, 1, "0x", {}), MINER: (0, 46000, "0x", {}),
            TYPED["flipped parity"]["authority"]: (1, 0, DESIGNATOR, {})})


if __name__ == "__main__":
    unittest.main()
