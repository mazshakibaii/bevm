"""Issue #21 seams: roots.py and harness.py as processes, plus the committed manifest. Offline.
The log1 state, root, log hash and gas are literals copied from EELS tests@v21.0.3
test_log1_non_const[fork_Osaka-state_test--v0]. Engines here are fakes that print fixed answers."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "adapters/state"
MANIFEST = ROOT / "evidence/state-baseline/manifest.jsonl"
PYTHON = Path(os.environ.get("BEVM_STATE_PYTHON", Path.home() / "sprint/stateenv/bin/python"))

SENDER = "0xd66f224cbd2fabb21b17bb53c56118f32f62ebd6"
TARGET = "0x4d017c7fb2764a2e9b8798a03f49c0fa7d1a789d"
COINBASE = "0x2adc25665018aa1fe0e6bc666dac8fc2697ff9ba"
POST = {
    SENDER: {"nonce": "0x01", "balance": "0x0de0b6b3a760a270", "code": "0x", "storage": {}},
    TARGET: {"nonce": "0x01", "balance": "0x00", "code": "0x303130313031a100", "storage": {}},
    COINBASE: {"nonce": "0x00", "balance": "0x010278", "code": "0x", "storage": {}},
}
PRE = {
    SENDER: {"nonce": "0x00", "balance": "0x0de0b6b3a7640000", "code": "0x", "storage": {}},
    TARGET: {"nonce": "0x01", "balance": "0x00", "code": "0x303130313031a100", "storage": {}},
}
LOGS = [{"address": TARGET, "topics": ["0x" + "00" * 32], "data": "0x"}]
STATE_ROOT = "0x830a0df2c9ffdab883d8acf87be1ad61ac8a4d5655a6a1108fda6641caf35453"
LOGS_HASH = "0x6fda99196cb9c347e9fd0eacfe732d7a188f92323de602ef4b1c549ffff2a41a"
EMPTY_ROOT = "0x56e81f171bcc55a6ff8345e692c0f86e5b48e01b996cadc001622fb5e363b421"
EMPTY_LOGS = "0x1dcc4de8dec75d7aab85b567b6ccd41ad312451b948a7413f0a142fd40d49347"

GOOD = {"id": "a", "status": "accepted", "output": "0x", "gasUsed": 0x5628, "success": True, "logs": LOGS, "post": POST}
BAD_NONCE = {"id": "b", "status": "invalid", "reason": "NONCE_MISMATCH_TOO_LOW"}
ORACLE = [
    {"id": "a", "stateRoot": STATE_ROOT, "logsHash": LOGS_HASH, "post": POST, "logs": LOGS,
     "gasUsed": 0x5628, "success": True, "exception": None},
    {"id": "b", "stateRoot": STATE_ROOT, "logsHash": EMPTY_LOGS, "post": POST, "logs": [],
     "gasUsed": None, "success": None, "exception": ["NONCE_MISMATCH_TOO_LOW"]},
]
INPUTS = [{"id": i, "fork": "Osaka", "env": {"currentNumber": "0x01"}, "pre": PRE, "txbytes": "0xf860"} for i in "ab"]

# Known answers only. An allocation it has never seen gets an all-zero root.
FAKE_ROOTS = f"""
import json, sys
for line in sys.stdin:
    r = json.loads(line)
    ok = r["post"] == {POST!r}
    print(json.dumps({{"id": r["id"], "stateRoot": "{STATE_ROOT}" if ok else "0x" + "00" * 32,
                      "logsHash": "{LOGS_HASH}" if r["logs"] else "{EMPTY_LOGS}"}}))
"""


def lines(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def accepted(**changes):
    return {**copy.deepcopy(GOOD), **changes}


class Harness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.write(INPUTS, ORACLE)
        (self.dir / "roots.py").write_text(FAKE_ROOTS)

    def write(self, inputs, oracle, frozen=ORACLE):
        (self.dir / "inputs.jsonl").write_text(lines(inputs))
        (self.dir / "oracle.jsonl").write_text(lines(oracle))
        (self.dir / "manifest.jsonl").write_text(lines(
            {"key": "key-" + i["id"], "caseId": i["id"], "inputSha256": digest(i), "oracleSha256": digest(o)}
            for i, o in zip(INPUTS, frozen)))

    def run_engine(self, body, *extra):
        """body is an engine's stdout, or Python source starting with #"""
        engine = self.dir / "engine.py"
        engine.write_text(body if body.startswith("#") else f"import sys\nsys.stdin.read()\nsys.stdout.write({body!r})\n")
        out = self.dir / "results.jsonl"
        out.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, "-B", STATE / "harness.py", self.dir, "--manifest", self.dir / "manifest.jsonl",
                               "--engine", f"{sys.executable} {engine}", "--roots", f"{sys.executable} {self.dir}/roots.py",
                               "--out", out, *extra], capture_output=True, text=True)
        rows = {r["key"]: r for r in map(json.loads, out.read_text().splitlines())} if out.exists() else {}
        return done.returncode, rows, done.stderr

    def first(self, reply, status, failure=None, code=1):
        got, rows, err = self.run_engine(lines([reply, BAD_NONCE]))
        self.assertEqual(got, code, err)
        self.assertEqual((rows["key-a"]["status"], rows["key-a"].get("class")), (status, failure), rows["key-a"])
        self.assertEqual(rows["key-b"]["status"], "pass")
        return rows["key-a"]

    def second(self, reply, status, failure):
        code, rows, err = self.run_engine(lines([GOOD, reply]))
        self.assertEqual(code, 1, err)
        self.assertEqual((rows["key-b"]["status"], rows["key-b"]["class"]), (status, failure))

    def test_correct_answers_pass_in_any_order(self):
        code, rows, err = self.run_engine(lines([BAD_NONCE, GOOD]))
        self.assertEqual((code, [r["status"] for r in rows.values()]), (0, ["pass", "pass"]), err)

    def test_each_wrong_field_fails(self):
        wrong = copy.deepcopy(POST)
        wrong[COINBASE]["balance"] = "0x010279"
        self.first(accepted(post=wrong), "fail", "state-root")
        self.first(accepted(logs=[]), "fail", "logs")
        self.first(accepted(gasUsed=0x5629), "fail", "gas-used")
        self.first(accepted(success=False), "fail", "success")

    def test_quantity_spelling_and_zero_slots_do_not_matter(self):
        same = copy.deepcopy(POST)
        same[COINBASE].update(nonce="0x0", balance="0x10278", storage={"0x05": "0x00"})
        # The fake hasher knows one spelling, so this also shows the harness canonicalises before hashing.
        self.first(accepted(post=same), "pass", code=0)

    def test_rejecting_a_valid_transaction_fails(self):
        self.first({"id": "a", "status": "invalid", "reason": "NONCE_MISMATCH_TOO_LOW"}, "fail", "rejected-valid")

    def test_only_the_expected_validation_class_passes(self):
        self.second({**BAD_NONCE, "reason": "INSUFFICIENT_ACCOUNT_FUNDS"}, "fail", "wrong-exception")
        self.second({**BAD_NONCE, "reason": "transaction rejected"}, "fail", "unclassified-rejection")
        self.second({**GOOD, "id": "b"}, "fail", "accepted-invalid")

    def test_unsupported_and_error_are_never_rejections(self):
        self.second({"id": "b", "status": "unsupported", "reason": "NONCE_MISMATCH_TOO_LOW"}, "unsupported", "unsupported")
        self.second({"id": "b", "status": "error", "reason": "NONCE_MISMATCH_TOO_LOW"}, "error", "engine-error")

    def test_reason_table_maps_whole_engine_messages(self):
        table = self.dir / "reasons.json"
        table.write_text(json.dumps({r"nonce \d+ too low, expected \d+": "NONCE_MISMATCH_TOO_LOW"}))
        reply = lines([GOOD, {**BAD_NONCE, "reason": "nonce 4 too low, expected 5"}])
        self.assertEqual(self.run_engine(reply, "--reasons", table)[0], 0)
        self.assertEqual(self.run_engine(reply)[0], 1)
        longer = reply.replace("expected 5", "expected 5 or more")
        self.assertEqual(self.run_engine(longer, "--reasons", table)[0], 1)

    def test_reviewed_revm_reasons_name_one_exception_each(self):
        # Wording from InvalidTransaction's Display in pinned REVM 6b2e655b, names from the EELS sample.
        table = STATE / "revm/reasons.json"
        for reason, name in (("nonce 4 too low, expected 5", "NONCE_MISMATCH_TOO_LOW"),
                             ("nonce 6 too high, expected 5", "NONCE_MISMATCH_TOO_HIGH"),
                             ("nonce overflow in transaction", "NONCE_IS_MAX"),
                             ("lack of funds (0) for max fee (1000000)", "INSUFFICIENT_ACCOUNT_FUNDS"),
                             ("gas floor (21010) exceeds the gas limit (21009)", "INTRINSIC_GAS_BELOW_FLOOR_GAS_COST"),
                             ("call gas cost (21000) exceeds the gas limit (20999)", "INTRINSIC_GAS_TOO_LOW"),
                             ("gas price is less than basefee", "INSUFFICIENT_MAX_FEE_PER_GAS")):
            with self.subTest(reason=reason):
                right, other = ([ORACLE[0], {**ORACLE[1], "exception": [e]}] for e in (name, "SENDER_NOT_EOA"))
                self.write(INPUTS, right, right)
                reply = {**BAD_NONCE, "reason": reason}
                self.assertEqual(self.run_engine(lines([GOOD, reply]), "--reasons", table)[0], 0)
                self.write(INPUTS, other, other)
                code, rows, _ = self.run_engine(lines([GOOD, reply]), "--reasons", table)
                self.assertEqual((code, rows["key-b"]["class"]), (1, "wrong-exception"))

    def test_malformed_replies_are_errors(self):
        extra = copy.deepcopy(POST)
        extra[COINBASE]["root"] = "0x"
        shouting = {**POST, COINBASE.upper().replace("0X", "0x"): POST[COINBASE]}
        for reply in (accepted(gasUsed="0x5628"), accepted(gasUsed=True), accepted(success=1), accepted(output="0x0"),
                      accepted(post=extra), accepted(post=shouting), accepted(note="x"), accepted(status="ok"),
                      accepted(post={**POST, "0x01": POST[COINBASE]}), {k: v for k, v in GOOD.items() if k != "output"},
                      accepted(logs=[{**LOGS[0], "topics": ["0x00"]}]), {"id": "a", "status": "invalid"}):
            with self.subTest(reply=reply):
                self.first(reply, "error", "malformed")

    def test_missing_crash_and_timeout_are_distinct(self):
        code, rows, _ = self.run_engine(lines([GOOD]))
        self.assertEqual((code, rows["key-b"]["status"], rows["key-b"]["class"]), (1, "error", "missing"))
        code, rows, _ = self.run_engine("#\nimport sys\nsys.exit(3)\n")
        self.assertEqual((code, {r["status"] for r in rows.values()}), (1, {"crash"}))
        code, rows, _ = self.run_engine("#\nimport time\ntime.sleep(30)\n", "--timeout", "0.5")
        self.assertEqual((code, {r["status"] for r in rows.values()}), (1, {"timeout"}))

    def test_unattributable_output_stops_the_run(self):
        for text in (lines([GOOD, GOOD]), lines([GOOD, {**BAD_NONCE, "id": "z"}]), "not json\n", "[]\n",
                     '{"id":"a","id":"b","status":"error","reason":"x"}\n'):
            with self.subTest(text=text):
                code, rows, _ = self.run_engine(text)
                self.assertEqual((code, rows), (2, {}))

    def test_changed_or_shortened_inputs_stop_the_run(self):
        oracle = copy.deepcopy(ORACLE)
        oracle[0]["gasUsed"] += 1
        for inputs, expected in ((INPUTS, oracle), (INPUTS[:1], ORACLE[:1]), ([{**INPUTS[0], "fork": "Prague"}, INPUTS[1]], ORACLE)):
            self.write(inputs, expected)
            self.assertEqual(self.run_engine(lines([GOOD, BAD_NONCE]))[0], 2)

    def test_second_root_program_is_compared(self):
        good = f"{sys.executable} {self.dir}/roots.py"
        reply = lines([GOOD, BAD_NONCE])
        self.assertEqual(self.run_engine(reply, "--check-roots", good)[0], 0)
        (self.dir / "bad.py").write_text(FAKE_ROOTS.replace(STATE_ROOT, "0x" + "11" * 32))
        code, rows, _ = self.run_engine(reply, "--check-roots", f"{sys.executable} {self.dir}/bad.py")
        self.assertEqual((code, rows["key-a"]["class"]), (1, "check-roots"))


@unittest.skipUnless(PYTHON.exists(), "needs the pinned trie environment, see adapters/state/README.md")
class Roots(unittest.TestCase):
    def hash(self, post, logs):
        done = subprocess.run([PYTHON, "-B", STATE / "roots.py"], input=lines([{"id": "x", "post": post, "logs": logs}]),
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_published_values(self):
        self.assertEqual(self.hash({}, []), {"id": "x", "stateRoot": EMPTY_ROOT, "logsHash": EMPTY_LOGS})
        self.assertEqual(self.hash(POST, LOGS), {"id": "x", "stateRoot": STATE_ROOT, "logsHash": LOGS_HASH})


class Manifest(unittest.TestCase):
    def test_frozen_selection(self):
        text = MANIFEST.read_text()
        rows = [json.loads(line) for line in text.splitlines()]
        self.assertEqual((len(rows), len({r["key"] for r in rows}), len({r["caseId"] for r in rows})), (20, 20, 20))
        self.assertEqual({(r["fork"], r["format"], r["variants"]) for r in rows}, {("Osaka", "state_test", 1)})
        self.assertEqual(sum(r["expect"] == "invalid" for r in rows), 8)
        self.assertNotIn("secret", text.lower())


if __name__ == "__main__":
    unittest.main()
