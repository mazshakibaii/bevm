"""Issue 24 checks at the command line of adapters/state/blood.py.

The decoder and engine are small stand-ins. Transactions, fields and senders come from tests/test_tx_vectors.json, signed
by libsecp256k1, which the driver does not use. Needs TX_PYTHON, see adapters/tx/README.md.
Set TX_DECODE to a decoder binary to repeat the field check with the real decoder.
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

from tests.test_tx import LIBRARIES, NATIVE, PYTHON

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "adapters/state/blood.py"
VECTORS = {v["name"]: v for v in json.loads((ROOT / "tests/test_tx_vectors.json").read_text())["valid"]}
ENV = {"currentCoinbase": "0x" + "2a" * 20, "currentBaseFee": "0x07"}
PRE = {"0x" + "AB" * 20: {"nonce": "0x00", "balance": "0x5", "code": "0x", "storage": {}}}
TARGET = "0x" + "11" * 20
TYPED = json.loads((ROOT / "tests/typed_vectors.json").read_text())
# Hand-written from the vector fields: one price fills both fees, and a legacy access list is empty.
WANT = {
    "legacy EIP-155 call data": {
        "type": 0, "sender": VECTORS["legacy EIP-155 call data"]["sender"], "nonce": "0x", "gasLimit": "0xc350",
        "to": TARGET, "value": "0x07", "data": "0x00ff01", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09",
        "accessList": []},
    "legacy pre-155 create": {
        "type": 0, "sender": VECTORS["legacy pre-155 create"]["sender"], "nonce": "0x03", "gasLimit": "0x015f90",
        "to": "0x", "value": "0x", "data": "0x600150", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09",
        "accessList": []},
    "access list": {
        "type": 1, "sender": VECTORS["access list"]["sender"], "nonce": "0x01", "gasLimit": "0xea60",
        "to": TARGET, "value": "0x05", "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09",
        "accessList": [{"address": TARGET, "storageKeys": ["0x" + "00" * 31 + "01"]}]},
    "dynamic fee": {
        "type": 2, "sender": VECTORS["dynamic fee"]["sender"], "nonce": "0x02", "gasLimit": "0x5208",
        "to": TARGET, "value": "0x05", "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x01",
        "accessList": []},
    "blob": {
        "type": 3, "sender": VECTORS["blob"]["sender"], "nonce": "0x", "gasLimit": "0x0186a0",
        "to": TARGET, "value": "0x", "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x01",
        "accessList": [], "maxFeePerBlobGas": "0x01", "blobVersionedHashes": ["0x01" + "00" * 31]},
    # Key 2 signed the tuple. The engine gets its address in place of the signature.
    "set code": {
        "type": 4, "sender": VECTORS["set code"]["sender"], "nonce": "0x", "gasLimit": "0x0186a0",
        "to": TARGET, "value": "0x", "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x01",
        "accessList": [], "authorizationList": [
            {"chainId": "0x01", "address": TARGET, "nonce": "0x", "authority": "0x2b5ad5c4795c026514f8317c7a215e218dccd6cf"}]},
}
DECODER = """
import json, sys
mode, table, log = sys.argv[1:]
table = json.load(open(table))
lines = sys.stdin.read().splitlines()
open(log, "w").write("\\n".join(lines))
if mode == "hang":
    import time; time.sleep(30)
for line in lines[mode == "short":]:
    print("garbage" if mode == "garbage" else json.dumps(table[json.loads(line)["txbytes"]]))
if mode == "extra":
    print(json.dumps({"status": "unsupported", "reason": "extra"}))
sys.exit(3 if mode == "crash" else 0)
"""
ENGINE = """
import json, sys
mode, log = sys.argv[1:]
text = sys.stdin.read()
open(log, "w").write(text)
if mode == "hang":
    import time; time.sleep(30)
ids = [json.loads(line)["id"] for line in text.splitlines()]
ids = {"short": ids[1:], "swap": ids[::-1], "extra": ids + ["zz"], "twice": ids + ids[:1], "other": ["zz"] + ids[1:]}.get(mode, ids)
for i in ids:
    print("garbage" if mode == "garbage" else json.dumps({"id": i, "status": "invalid", "reason": mode if "_" in mode else "ENGINE_" + i.upper()}))
sys.exit(3 if mode == "crash" else 0)
"""


def case(i, txbytes, **extra):
    return {"id": i, "fork": "Osaka", "env": ENV, "pre": PRE, "txbytes": txbytes, **extra}


@unittest.skipUnless(LIBRARIES, "TX_PYTHON lacks adapters/tx/requirements.txt")
class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        (self.dir / "decoder.py").write_text(DECODER)
        (self.dir / "engine.py").write_text(ENGINE)

    def drive(self, rows, decoder="echo", engine="echo", table=None, native=None):
        table = table or {v["txbytes"]: v["decoded"] for v in VECTORS.values()}
        (self.dir / "table.json").write_text(json.dumps(table))
        python = [sys.executable, "-B"]
        fake = shlex.join([*python, str(self.dir / "decoder.py"), decoder, str(self.dir / "table.json"), str(self.dir / "seen")])
        run = shlex.join([*python, str(self.dir / "engine.py"), engine, str(self.dir / "sent")])
        text = rows if isinstance(rows, str) else "".join(json.dumps(r) + "\n" for r in rows)
        done = subprocess.run([PYTHON, "-B", DRIVER, "--decoder", native or fake, "--engine", run, "--timeout", "2"],
                              input=text, text=True, capture_output=True, cwd=self.dir)
        return done, [json.loads(line) for line in done.stdout.splitlines()]

    def sent(self):
        path = self.dir / "sent"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def assertStops(self, done):
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertTrue(done.stderr.startswith("ERROR"), done.stderr)

    def check_fields(self, native=None):
        done, rows = self.drive([case(f"c{n}", VECTORS[name]["txbytes"]) for n, name in enumerate(WANT)], native=native)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.sent(), [{"id": f"c{n}", "fork": "Osaka", "env": ENV, "pre": PRE, "tx": tx}
                                       for n, tx in enumerate(WANT.values())])
        self.assertEqual(rows, [{"id": f"c{n}", "status": "invalid", "reason": f"ENGINE_C{n}"} for n in range(len(WANT))])

    def test_engine_gets_explicit_fields_and_the_recovered_sender(self):
        self.check_fields()
        self.assertEqual([json.loads(x) for x in (self.dir / "seen").read_text().splitlines()],
                         [{"txbytes": VECTORS[name]["txbytes"], "fork": "Osaka"} for name in WANT])

    @unittest.skipUnless(NATIVE, "Set TX_DECODE to a decoder binary")
    def test_real_decoder_gives_the_same_fields(self):
        self.check_fields(native=shlex.quote(str(Path(NATIVE).resolve())))

    def test_refusals_keep_input_order_and_never_reach_the_engine(self):
        call = VECTORS["dynamic fee"]
        high_s = dict(VECTORS["access list"]["decoded"], s="0x" + "ff" * 32)
        table = {v["txbytes"]: v["decoded"] for v in VECTORS.values()}
        table |= {"0x01": {"status": "invalid", "error": "TransactionException.RLP_ERROR_EOF"},
                  "0x02": {"status": "unsupported", "reason": "gap"},
                  VECTORS["access list"]["txbytes"]: high_s,
                  VECTORS["legacy EIP-155 call data"]["txbytes"]: dict(VECTORS["legacy EIP-155 call data"]["decoded"], value="0x08")}
        done, rows = self.drive([case("a", "0x01"), case("b", call["txbytes"]), case("c", "0x02"),
                                 case("d", VECTORS["blob"]["txbytes"]), case("e", VECTORS["set code"]["txbytes"]),
                                 case("f", VECTORS["access list"]["txbytes"]),
                                 case("g", VECTORS["legacy EIP-155 call data"]["txbytes"]),
                                 case("h", call["txbytes"], fork="BPO1")], table=table)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(r["id"], r["status"]) for r in rows],
                         [("a", "invalid"), ("b", "invalid"), ("c", "unsupported"), ("d", "invalid"),
                          ("e", "invalid"), ("f", "error"), ("g", "error"), ("h", "unsupported")])
        self.assertEqual([rows[0]["reason"], rows[1]["reason"], rows[2]["reason"]],
                         ["TransactionException.RLP_ERROR_EOF", "ENGINE_B", "gap"])
        self.assertEqual([r["id"] for r in self.sent()], ["b", "d", "e"])

    def test_known_forks_reach_the_engine_whole_and_others_never_do(self):
        tx, env = VECTORS["dynamic fee"]["txbytes"], {**ENV, "slotNumber": "0x07"}
        done, rows = self.drive([case("a", tx), case("b", tx, fork="Amsterdam", env=env), case("c", tx, fork="Prague"), case("d", tx, fork="BPO2")])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(r["id"], r["status"]) for r in rows], [("a", "invalid"), ("b", "invalid"), ("c", "invalid"), ("d", "unsupported")])
        self.assertEqual([(r["id"], r["fork"], r["env"], r["tx"]) for r in self.sent()],
                         [("a", "Osaka", ENV, WANT["dynamic fee"]), ("b", "Amsterdam", env, WANT["dynamic fee"]),
                          ("c", "Prague", ENV, WANT["dynamic fee"])])

    def test_frontier_takes_the_other_signature_of_a_message(self):
        # EIP-2: n - s with the other parity has the same signer. Every later fork refuses it.
        vector, order = VECTORS["legacy pre-155 create"], 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
        old = {k: vector["decoded"][k][2:] for k in ("v", "s")}
        new = {"v": f"{55 - int(old['v'], 16):x}", "s": f"{order - int(old['s'], 16):064x}"}
        tail = f"a0{vector['decoded']['r'][2:]}a0"
        self.assertEqual(vector["txbytes"].count(old["v"] + tail + old["s"]), 1)
        txbytes = vector["txbytes"].replace(old["v"] + tail + old["s"], new["v"] + tail + new["s"])
        table = {txbytes: vector["decoded"] | {k: "0x" + x for k, x in new.items()}}
        done, rows = self.drive([case("a", txbytes, fork="Frontier"), case("b", txbytes, fork="Homestead")], table=table)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(rows[1], {"id": "b", "status": "invalid", "reason": "TransactionException.INVALID_SIGNATURE_VRS"})
        # On Homestead nobody signed it. The engine may still name a fault that comes before the signature.
        self.assertEqual([r["tx"] for r in self.sent()], [WANT["legacy pre-155 create"], WANT["legacy pre-155 create"] | {"sender": "0x" + "00" * 20}])
        table = {txbytes: table[txbytes] | {"s": "0x" + "ee" * 32}}
        done, rows = self.drive([case("a", txbytes, fork="Frontier")], table=table)
        self.assertEqual(rows[0]["status"], "error")

    def test_bad_signature_is_an_ethereum_rejection(self):
        # EIP-155 allows v = 37 or 38 on chain 1. Here v = 39, chain 2, in both the bytes and the decoded fields.
        vector = VECTORS["legacy EIP-155 call data"]
        txbytes = vector["txbytes"].replace("0126a0", "0127a0")
        self.assertNotEqual(txbytes, vector["txbytes"])
        done, rows = self.drive([case("a", txbytes)], table={txbytes: dict(vector["decoded"], v="0x27")})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(rows, [{"id": "a", "status": "invalid", "reason": "TransactionException.INVALID_CHAINID"}])
        # Osaka checks gas, nonce and priority fee before the chain. The engine gets no signer and speaks only for those.
        self.assertEqual([r["tx"]["sender"] for r in self.sent()], ["0x" + "00" * 20])
        for fork, said, want in (("Osaka", "NONCE_IS_MAX", "NONCE_IS_MAX"), ("Osaka", "INSUFFICIENT_MAX_FEE_PER_GAS", "TransactionException.INVALID_CHAINID"),
                                 ("Amsterdam", "NONCE_IS_MAX", "TransactionException.INVALID_CHAINID")):
            with self.subTest(fork=fork, said=said):
                done, rows = self.drive([case("a", txbytes, fork=fork)], engine=said, table={txbytes: dict(vector["decoded"], v="0x27")})
                self.assertEqual((done.returncode, [r["reason"] for r in rows]), (0, [want]), done.stderr)
        self.assertEqual([r["fork"] for r in self.sent()], ["Osaka"])

    def test_a_refusal_with_a_transaction_leaves_the_name_to_the_engine(self):
        vector = VECTORS["dynamic fee"]
        refused = {"status": "invalid", "error": "TransactionException.NONCE_IS_MAX", "tx": vector["decoded"]}
        done, rows = self.drive([case("a", vector["txbytes"])], table={vector["txbytes"]: refused})
        self.assertEqual((done.returncode, [r["reason"] for r in rows]), (0, ["ENGINE_A"]), done.stderr)
        # Fields that are not those of the bytes are still an error.
        refused["tx"] = dict(vector["decoded"], value="0x06")
        done, rows = self.drive([case("a", vector["txbytes"])], table={vector["txbytes"]: refused})
        self.assertEqual((done.returncode, [r["status"] for r in rows]), (0, ["error"]), done.stderr)

    def test_integer_with_a_leading_zero_is_a_decoder_error(self):
        # The same transaction with value 0x0007: two more bytes, in the item and in the list length.
        vector = VECTORS["legacy EIP-155 call data"]
        txbytes = vector["txbytes"].replace("0xf861", "0xf863").replace("11078300ff01", "118200078300ff01")
        done, rows = self.drive([case("a", txbytes)], table={txbytes: dict(vector["decoded"], value="0x0007")})
        self.assertEqual((done.returncode, [r["status"] for r in rows]), (0, ["error"]), done.stderr)
        self.assertIn("bad integer as value", rows[0]["reason"])
        self.assertEqual(self.sent(), [])

    def test_an_unrecoverable_authority_is_sent_as_0x(self):
        txbytes = TYPED["parity 2"]["txbytes"]
        fields = VECTORS["set code"]["decoded"]
        names = ("chainId", "address", "nonce", "yParity", "r", "s")
        decoded = dict(fields, authorizationList=[dict(zip(names, TYPED["parity 2"]["tuple"]))],
                       **dict(zip("vrs", self.signature(txbytes))))
        done, rows = self.drive([case("a", txbytes)], table={txbytes: decoded})
        self.assertEqual((done.returncode, rows), (0, [{"id": "a", "status": "invalid", "reason": "ENGINE_A"}]), done.stderr)
        self.assertEqual(self.sent()[0]["tx"]["authorizationList"],
                         [{"chainId": "0x01", "address": "0x" + "22" * 20, "nonce": "0x", "authority": "0x"}])

    @staticmethod
    def signature(txbytes):
        """The last three items of a vector whose r and s are both 32 bytes long."""
        v, r, s = txbytes[-134:-132], txbytes[-130:-66], txbytes[-64:]
        assert txbytes[-132:-130] == txbytes[-66:-64] == "a0"
        return "0x" if v == "80" else "0x" + v, "0x" + r, "0x" + s

    def test_child_faults_stop_the_run_and_are_never_rejections(self):
        rows = [case("a", VECTORS["dynamic fee"]["txbytes"]), case("b", VECTORS["access list"]["txbytes"])]
        for child, modes in (("decoder", ("short", "extra", "garbage", "crash", "hang")),
                             ("engine", ("short", "extra", "twice", "swap", "other", "garbage", "crash", "hang"))):
            for mode in modes:
                with self.subTest(child=child, mode=mode):
                    self.assertStops(self.drive(rows, **{child: mode})[0])

    def test_bad_input_stops_before_any_child_runs(self):
        good = case("a", VECTORS["dynamic fee"]["txbytes"])
        line = json.dumps(good)
        for name, rows in {"expected value": [dict(good, post={})], "missing": [{k: v for k, v in good.items() if k != "env"}],
                           "repeated id": [good, good], "duplicate key": line[:-1] + ',"id":"b"}\n',
                           "txbytes": [dict(good, txbytes="0x0")], "txbytes type": [dict(good, txbytes=1)],
                           "blank line": line + "\n\n", "not JSON": "x\n"}.items():
            with self.subTest(name):
                self.assertStops(self.drive(rows)[0])
                self.assertFalse((self.dir / "seen").exists())


if __name__ == "__main__":
    unittest.main()
