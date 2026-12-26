"""Issues 30 and 109: which fault wins when a transaction has several.

Expected names follow validate_transaction and check_transaction in the pinned EELS fork.py. Osaka, and every fork before it as
far as it has the rule: gas, init code, highest nonce, priority fee, block gas, chain ID, signature with recovery, fee, blobs,
empty list. Amsterdam: chain ID, signature, highest nonce, init code, priority fee, blobs, empty list, gas, fee.
The bytes of CASES are literals from the frozen fixtures, or those with one field changed by hand. rejection_vectors.json has
transactions signed with toy key 1. Its names were read from that order, and EELS gives the same ones.
Needs TX_DECODE (a decoder binary) and TX_PYTHON, see adapters/tx/README.md. Issue 109 also needs BEVM_TX.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tests.test_state_blood import DRIVER, ENV, PRE
from tests.test_tx import LIBRARIES, NATIVE, PYTHON

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "evidence/S02/fixtures/transaction_tests/for_osaka/prague/eip7702_set_code_tx/invalid_tx/empty_authorization_list.json"
P = 2**256 - 2**32 - 977
N = "fffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141"
OVER_HALF = "7fffffffffffffffffffffffffffffff5d576e7357a4501ddfe92f46681b20a1"
FIELDS = "808007840100000094f89a03b42ea1412874da2cf1ae48956f73d060390180c0c0"
# The signature of the frozen chain ID fixture. On another chain ID it still recovers, to some other sender.
SIGNED = "01a090abe3293b7fe840d0358e760fd4c61a8c006438cfdab7f1128c41311af488b2a05a2b3d61820cb18ea2292025f195d59a66c726bff56cc982c331bf48a181e25b"
CHAIN, VRS, EMPTY = "INVALID_CHAINID", "INVALID_SIGNATURE_VRS", "TYPE_4_EMPTY_AUTHORIZATION_LIST"
VECTORS = json.loads((ROOT / "tests/rejection_vectors.json").read_text())
FORKS = ("Frontier Homestead TangerineWhistle SpuriousDragon Byzantium ConstantinopleFix Istanbul Berlin London Paris Shanghai Cancun Prague "
         "Osaka Amsterdam").split()
SINCE = {"currentBaseFee": "London", "currentRandom": "Paris", "currentExcessBlobGas": "Cancun", "slotNumber": "Amsterdam"}


def first_faults():
    """The input rows and the expected names of rejection_vectors.json, for each fork."""
    for at, fork in enumerate(FORKS):
        env = {k: v for k, v in VECTORS["env"].items() if k not in SINCE or FORKS.index(SINCE[k]) <= at}
        newest = sum(FORKS.index(first) <= at for first in ("Berlin", "London", "Cancun", "Prague"))
        rows, names = [], {}
        for name, case in VECTORS["cases"].items():
            rows.append({"id": name, "fork": fork, "env": env, "pre": VECTORS["pre"], "txbytes": case["txbytes"]})
            kind = int(case["txbytes"][2:4], 16)
            # A fork without entry has the order of Osaka. It can't read a type that comes later.
            names[name] = f"TYPE_{kind}_TX_PRE_FORK" if newest < kind < 128 else case.get(fork, case["Osaka"])
        yield fork, rows, names


# An engine that can run nothing leaves the decoder's own names.
SILENT = """
import json, sys
for line in sys.stdin:
    print(json.dumps({"id": json.loads(line)["id"], "status": "unsupported", "reason": "nothing runs here"}))
"""
CASES = {
    "s over half the order": ("04f84501" + FIELDS + "1b01a0" + OVER_HALF, VRS),
    "s at the order": ("04f84501" + FIELDS + "1b01a0" + N, VRS),
    "r at the order": ("04f84501" + FIELDS + "1ba0" + N + "01", VRS),
    "parity 34": ("04e501" + FIELDS + "220101", VRS),
    "chain 2": ("04f86502" + FIELDS + SIGNED, CHAIN),
    "chain 2 and parity 34": ("04e502" + FIELDS + "220101", CHAIN),
    "r is no point on the curve": ("04e501" + FIELDS + "010501", VRS),
    "only the list is empty": ("04f86501" + FIELDS + SIGNED, EMPTY),
}


@unittest.skipUnless(LIBRARIES and NATIVE, "Needs TX_PYTHON libraries and TX_DECODE")
class RejectionOrder(unittest.TestCase):
    def reasons(self, cases):
        with tempfile.TemporaryDirectory() as folder:
            engine = Path(folder) / "engine.py"
            engine.write_text(SILENT)
            return self.replies([{"id": i, "fork": "Osaka", "env": ENV, "pre": PRE, "txbytes": tx} for i, tx in cases.items()], PYTHON, engine)

    def replies(self, rows, *engine):
        command = [str(PYTHON), "-B", str(DRIVER), "--decoder", str(NATIVE), "--engine", shlex.join(map(str, engine))]
        done = subprocess.run(command, input="".join(json.dumps(r) + "\n" for r in rows), text=True, capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual({r["status"] for r in replies}, {"invalid"})
        return {r["id"]: r["reason"].removeprefix("TransactionException.") for r in replies}

    def test_order(self):
        # Euler's criterion: 5**3 + 7 is not a square, so no point has x = 5.
        self.assertEqual(pow(5**3 + 7, (P - 1) // 2, P), P - 1)
        self.assertEqual(self.reasons({n: "0x" + tx for n, (tx, _) in CASES.items()}), {n: want for n, (_, want) in CASES.items()})

    @unittest.skipUnless(os.environ.get("BEVM_TX"), "Set BEVM_TX to the engine")
    def test_order_of_each_fork(self):
        for fork, rows, names in first_faults():
            with self.subTest(fork):
                self.assertEqual(self.replies(rows, Path(os.environ["BEVM_TX"]).resolve()), names)

    def test_frozen_empty_list(self):
        (case,) = json.loads(FIXTURE.read_text()).values()
        self.assertEqual(self.reasons({"frozen": case["txbytes"]}), {"frozen": EMPTY})


if __name__ == "__main__":
    unittest.main()
