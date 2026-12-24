"""Issue 20 checks at the oracle command line and its reusable sender/hash functions.

Expected values are the frozen fixtures, the EIP-155 worked example, and vectors signed by libsecp256k1 (coincurve),
which the oracle does not use. Library checks need TX_PYTHON, built from adapters/tx/requirements.txt.
Set TX_DECODE to a decoder binary to run the native checks.
"""
import collections
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ORACLE = ROOT / "adapters/tx/oracle.py"
FAKE = ROOT / "tests/test_tx_fake.py"
FIXTURES = ROOT / "evidence/S02/fixtures"
MANIFEST = ROOT / "evidence/S02/osaka-transaction.jsonl"
VECTORS = json.loads((ROOT / "tests/test_tx_vectors.json").read_text())
PYTHON = os.environ.get("TX_PYTHON", str(Path.home() / "sprint/txenv/bin/python"))
NATIVE = os.environ.get("TX_DECODE")


def has_libraries():
    try:
        return subprocess.run([PYTHON, "-c", "import eth_keys, eth_hash.auto, rlp"], capture_output=True).returncode == 0
    except OSError:
        return False


LIBRARIES = has_libraries()


def frozen():
    for line in MANIFEST.read_text().splitlines():
        row = json.loads(line)
        case = json.loads((FIXTURES / row["json_path"]).read_text())[row["id"]]
        yield row["key"], case["txbytes"], case["result"]["Osaka"]


def answers():
    """Cheat sheet for the fake: first accepted error, or the hand-split fields of the one valid row."""
    fields = {"status": "decoded", "type": 0, "nonce": "0x", "gasPrice": "0x0a", "gasLimit": "0x7530",
              "to": "0xc0f6dc9e5836f54caadbf59cc69346c508e1992b", "value": "0x01", "data": "0x", "v": "0x26",
              "r": "0x5620163c1c60b8e79c827610d50d89a9dbff17febe1e604c539f902de467f68d",
              "s": "0x10bb198840c4c29c297d4b36b0c6d057cfa5df4d5b01ef8ab4e3ae12c1ccde59"}
    return {tx: {"status": "invalid", "error": want["exception"].split("|")[0]} if "exception" in want else fields
            for _, tx, want in frozen()}


@unittest.skipUnless(LIBRARIES, "TX_PYTHON lacks adapters/tx/requirements.txt")
class Harness(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def score(self, mode, table=None, timeout="5"):
        (self.root / "answers.json").write_text(json.dumps(table or answers()))
        out = self.root / "results.jsonl"
        got = subprocess.run([PYTHON, "-B", ORACLE, "score", "--results", out, "--timeout", timeout, "--",
                              sys.executable, "-B", FAKE, mode, self.root / "answers.json", self.root / "log"],
                             text=True, capture_output=True)
        rows = [json.loads(line) for line in out.read_text().splitlines()] if out.exists() else []
        return got, rows

    def assertAll(self, mode, status, **kw):
        got, rows = self.score(mode, **kw)
        self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
        self.assertEqual(collections.Counter(r["status"] for r in rows), {status: 94})

    def test_right_answers_score_94_and_only_txbytes_is_sent(self):
        got, rows = self.score("echo")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertIn("94/94", got.stdout)
        sent = [json.loads(line) for line in (self.root / "log").read_text().splitlines()]
        self.assertCountEqual(sent, [{"txbytes": tx} for _, tx, _ in frozen()])

    def test_generic_rejection_only_matches_its_own_class(self):
        got, rows = self.score("generic")
        self.assertEqual(got.returncode, 1)
        # The accepting rows come from the fixtures, not from the harness.
        accept = {k for k, _, want in frozen() if "TransactionException.RLP_ERROR_EOF" in want.get("exception", "").split("|")}
        self.assertEqual({r["key"] for r in rows if r["status"] == "pass"}, accept)
        self.assertLess(len(accept), 10)

    def test_infrastructure_failures_are_never_rejections(self):
        for mode in ("omit", "garbage", "extra", "joined"):
            with self.subTest(mode):
                self.assertAll(mode, "error")

    def test_unsupported_is_reported(self):
        self.assertAll("unsupported", "unsupported")

    def test_crash_is_reported(self):
        self.assertAll("crash", "crash")

    def test_timeout_is_reported(self):
        self.assertAll("hang", "timeout", timeout="0.2")


# EIP-155's worked example, with its published sender. The hash is of the published signed bytes.
EIP155 = {
    "name": "EIP-155 example",
    "txbytes": "0xf86c098504a817c800825208943535353535353535353535353535353535353535880de0b6b3a76400008025a0"
               "28ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276a0"
               "67cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83",
    "decoded": {"status": "decoded", "type": 0, "nonce": "0x09", "gasPrice": "0x04a817c800", "gasLimit": "0x5208",
                "to": "0x" + "35" * 20, "value": "0x0de0b6b3a7640000", "data": "0x", "v": "0x25",
                "r": "0x28ef61340bd939bc2195fe537567866003e1a15d3c71ff63e1590620aa636276",
                "s": "0x67cbe9d8997f761aecb703304b3800ccf555c9f3dc64214b297fb1966a3b6d83"},
    "sender": "0x9d8a62f656a8d1615c1294fd71e9cfb3e4855a4f",
    "intrinsicGas": "0x5208",
}
VALID = [EIP155, *VECTORS["valid"]]
RAW = EIP155["txbytes"]
TX = "TransactionException."
# Hand-edited copies of the EIP-155 example. Names come from the frozen fixtures' use of each error.
MALFORMED = [
    ("last byte dropped", RAW[:-2], {TX + "RLP_ERROR_EOF"}),
    ("trailing byte", RAW + "00", {TX + "RLP_ERROR_SIZE"}),
    ("nonce with leading zero", RAW.replace("0xf86c09", "0xf86e820009"), {TX + "RLP_LEADING_ZEROS_NONCE"}),
    ("19-byte address", RAW.replace("0xf86c", "0xf86b").replace("94" + "35" * 20, "93" + "35" * 19),
     {TX + "ADDRESS_TOO_SHORT"}),
    ("21-byte address", RAW.replace("0xf86c", "0xf86d").replace("94" + "35" * 20, "95" + "35" * 21),
     {TX + "ADDRESS_TOO_LONG"}),
]


def inspect(command, transactions):
    """One oracle observation per transaction, through the command line."""
    feed = "".join(json.dumps({"txbytes": tx}) + "\n" for tx in transactions)
    got = subprocess.run([PYTHON, "-B", ORACLE, "inspect", "--", *map(str, command)], input=feed, text=True,
                         capture_output=True, check=True)
    return [json.loads(line) for line in got.stdout.splitlines()]


@unittest.skipUnless(LIBRARIES, "TX_PYTHON lacks adapters/tx/requirements.txt")
class Adapter(unittest.TestCase):
    def observe(self, pairs):
        with tempfile.TemporaryDirectory() as temp:
            table = Path(temp) / "answers.json"
            table.write_text(json.dumps(dict(pairs)))
            return inspect([sys.executable, "-B", FAKE, "echo", table, Path(temp) / "log"], [tx for tx, _ in pairs])

    def test_independent_transactions_recover_sender_hash_and_gas(self):
        for case, seen in zip(VALID, self.observe([(c["txbytes"], c["decoded"]) for c in VALID]), strict=True):
            with self.subTest(case["name"]):
                self.assertEqual(seen["outcome"], "valid", seen)
                self.assertEqual({k: seen[k] for k in ("sender", "hash", "intrinsicGas") if k in case},
                                 {k: case[k] for k in ("sender", "hash", "intrinsicGas") if k in case})

    def test_wrong_field_is_a_disagreement(self):
        for name in ("nonce", "gasPrice", "gasLimit", "to", "value", "data", "v", "r", "s"):
            with self.subTest(name):
                seen, = self.observe([(RAW, {**EIP155["decoded"], name: "0x77"})])
                self.assertEqual((seen["outcome"], seen["stage"]), ("disagree", "adapter"))

    def test_wrong_list_is_a_disagreement(self):
        fields = {1: ("accessList",), 3: ("accessList", "blobVersionedHashes"), 4: ("accessList", "authorizationList")}
        checked = 0
        for case in VALID:
            for name in fields.get(case["decoded"]["type"], ()):
                with self.subTest(case["name"], field=name):
                    seen, = self.observe([(case["txbytes"], {**case["decoded"], name: ["0x77"]})])
                    self.assertEqual((seen["outcome"], seen["stage"]), ("disagree", "adapter"), seen)
                    checked += 1
        self.assertGreaterEqual(checked, 5)

    def test_missing_field_is_a_disagreement(self):
        for case in VALID:
            for name in case["decoded"].keys() - {"status", "type", "nonce", "gasLimit", "to", "value", "data", "v", "r", "s"}:
                if name == "gasPrice":
                    continue  # The interface check already reports this as an error.
                with self.subTest(case["name"], field=name):
                    fields = {k: v for k, v in case["decoded"].items() if k != name}
                    seen, = self.observe([(case["txbytes"], fields)])
                    self.assertEqual((seen["outcome"], seen["stage"]), ("disagree", "adapter"), seen)

    def test_accepting_malformed_bytes_is_not_repaired(self):
        for name, tx, _ in MALFORMED:
            with self.subTest(name):
                seen, = self.observe([(tx, EIP155["decoded"])])
                self.assertEqual(seen["outcome"], "disagree", seen)

    def test_signature_errors_belong_to_the_adapter(self):
        # The frozen v, r and s rows decode cleanly. Split by hand from their shared template.
        fields = {"status": "decoded", "type": 0, "nonce": "0x", "gasPrice": "0x0a", "gasLimit": "0x7530",
                  "to": "0x95d1be958d22adf294428c13cc71d89ff320bfd3", "value": "0x01", "data": "0x", "v": "0x26",
                  "r": "0xb08e73e275d6dc04d76348f5a7c00ac633b73677e2a3b105eab67d02aa719659",
                  "s": "0x093c70cecf02d5adec11e7e7b3e2f5581ae57c3e99c08fd6fc48098accf67764"}
        edits = {"v_zero": {"v": "0x"}, "v_29": {"v": "0x1d"}, "v_255": {"v": "0xff"}, "r_zero": {"r": "0x"},
                 "s_zero": {"s": "0x"}}
        found = 0
        names = {json.loads(line)["key"]: json.loads(line)["id"] for line in MANIFEST.read_text().splitlines()}
        for key, tx, want in frozen():
            edit = next((e for n, e in edits.items() if "test_invalid_signature_values" in names[key]
                         and names[key].endswith(n + "]")), None)
            if edit is not None:
                found += 1
                seen, = self.observe([(tx, {**fields, **edit})])
                self.assertEqual((seen["outcome"], seen["stage"]), ("invalid", "adapter"), seen)
                self.assertIn(seen["error"], want["exception"].split("|"))
        self.assertEqual(found, 5)


@unittest.skipUnless(LIBRARIES and NATIVE, "Set TX_DECODE and TX_PYTHON for native checks")
class Native(unittest.TestCase):
    def test_valid_transactions_are_not_rejected(self):
        for case, seen in zip(VALID, inspect([NATIVE], [c["txbytes"] for c in VALID]), strict=True):
            with self.subTest(case["name"]):
                self.assertEqual((seen["outcome"], seen.get("sender")), ("valid", case["sender"]), seen)

    def test_malformed_controls_get_their_own_error(self):
        for (name, _, errors), seen in zip(MALFORMED, inspect([NATIVE], [m[1] for m in MALFORMED]), strict=True):
            with self.subTest(name):
                self.assertEqual((seen["outcome"], seen["stage"]), ("invalid", "decoder"), seen)
                self.assertIn(seen["error"], errors)

    def test_every_truncation_and_trailing_byte_is_rejected(self):
        batch = [c["txbytes"][:end] for c in VALID for end in range(2, len(c["txbytes"]), 2)]
        batch += [c["txbytes"] + tail for c in VALID for tail in ("00", "80", "c0", "ff")]
        feed = "".join(json.dumps({"txbytes": tx}) + "\n" for tx in batch)
        done = subprocess.run([NATIVE], input=feed, text=True, capture_output=True, timeout=10, check=True)
        for tx, line in zip(batch, done.stdout.splitlines(), strict=True):
            self.assertEqual(json.loads(line)["status"], "invalid", tx)

    def test_list_fields_are_reported(self):
        for case in VALID:
            done = subprocess.run([NATIVE], input=json.dumps({"txbytes": case["txbytes"]}) + "\n", text=True,
                                  capture_output=True, timeout=10, check=True)
            kind = json.loads(done.stdout)
            want = {0: set(), 1: {"accessList"}, 2: {"accessList"}, 3: {"accessList", "blobVersionedHashes"},
                    4: {"accessList", "authorizationList"}}[kind["type"]]
            self.assertLessEqual(want, set(kind), case["name"])

    def test_batch_answers_in_order(self):
        batch = [c["txbytes"] for c in VALID] + [m[1] for m in MALFORMED]
        feed = "".join(json.dumps({"txbytes": tx}) + "\n" for tx in batch)
        run = lambda text: subprocess.run([NATIVE], input=text, text=True, capture_output=True, timeout=10, check=True)
        lines = [json.loads(line) for line in run(feed).stdout.splitlines()]
        self.assertEqual(lines, [json.loads(run(json.dumps({"txbytes": tx}) + "\n").stdout) for tx in batch])


if __name__ == "__main__":
    unittest.main()
