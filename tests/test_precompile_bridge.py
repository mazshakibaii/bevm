"""Issue 35 checks at the command line of adapters/precompile/bridge.py.

The fake engine and backend follow the wire in the #35 contract. The fake backend computes identity and SHA-256 only.
The real run needs TX_PYTHON, TX_DECODE, BEVM_TX (built with --native support) and NATIVE_PRECOMPILE.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

from tests.test_tx import LIBRARIES, PYTHON

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "adapters/precompile/bridge.py"
REAL = {n: os.environ.get(n) for n in ("TX_DECODE", "BEVM_TX", "NATIVE_PRECOMPILE")}
SHA, IDENTITY = ("0x" + "00" * 19 + end for end in ("02", "04"))
# Each case lists the calls it makes. An input of null means the output of the call before it.
ENGINE = """
import json, sys
mode, log, *flags = sys.argv[1:]
lines = sys.stdin.read().splitlines()
with open(log, "a") as out:
    out.write(json.dumps({"flags": flags, "rows": [json.loads(x) for x in lines]}) + "\\n")
if mode == "hang":
    import time; time.sleep(30)
def reply(row):
    if flags != ["--native"]:
        return {"id": row["id"], "status": "unsupported", "reason": "opcode 0xf1"}
    case, last = row["case"], "0x"
    assert row["id"] == case["id"] and set(row) == {"id", "natives", "case"}
    if case.get("invalid"):
        return {"id": row["id"], "status": "invalid", "reason": case["invalid"]}
    for call in case["calls"]:
        want = dict(call, input=last if call["input"] is None else call["input"])
        found = [n["result"] for n in row["natives"] if {k: n[k] for k in want} == want]
        assert len(found) < 2, "repeated answer"
        if not found or mode == "stuck":
            bad = {"fields": {"extra": 1}, "gas": {"gas": 16777217}, "bool": {"gas": True}, "hex": {"input": "0x0"}, "address": {"address": "0x04"}}
            return {"id": row["id"], "status": "pending", "request": {**want, **bad.get(mode, {})}}
        last = found[0].get("output", "0x")
    return {"id": row["id"], "status": "accepted", "output": last, "gasUsed": 21000, "success": True, "logs": [], "post": {}}
out = [json.dumps(reply(json.loads(x))) for x in lines]
out = {"short": out[1:], "swap": out[::-1], "twice": out + out[:1], "garbage": ["garbage"], "status": ['{"id":"a","status":"odd"}'] + out[1:]}.get(mode, out)
print("\\n".join(out))
sys.exit(3 if mode == "crash" else 0)
"""
BACKEND = """
import hashlib, json, sys
mode, log = sys.argv[1:]
rows = [json.loads(x) for x in sys.stdin.read().splitlines()]
with open(log, "a") as out:
    out.write(json.dumps(rows) + "\\n")
if mode == "hang":
    import time; time.sleep(30)
def reply(row):
    data = bytes.fromhex(row["input"][2:])
    if mode in ("unsupported", "error", "halted"):
        return {"id": row["id"], "status": mode, "reason": "why"}
    if mode == "over":
        return {"id": row["id"], "status": "done", "gasUsed": row["gas"] + 1, "output": "0x"}
    if mode == "output":
        return {"id": row["id"], "status": "done", "gasUsed": 1, "output": "0x0"}
    if mode == "nogas":
        return {"id": row["id"], "status": "done", "output": "0x"}
    out = data if row["address"].endswith("4") else hashlib.sha256(data).digest()
    return {"id": row["id"], "status": "done", "gasUsed": 1, "output": "0x" + out.hex()}
out = [json.dumps(reply(r)) for r in rows]
out = {"short": out[1:], "swap": out[::-1], "garbage": ["garbage"], "extra": out + ['{"id":"zz","status":"error","reason":"x"}']}.get(mode, out)
print("\\n".join(out))
sys.exit(3 if mode == "crash" else 0)
"""


def call(address, data, gas=100):
    return {"address": address, "gas": gas, "input": data}


def sha(data):
    return hashlib.sha256(data).digest()


class Bridge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        (self.dir / "engine.py").write_text(ENGINE)
        (self.dir / "backend.py").write_text(BACKEND)

    def drive(self, rows, engine="ok", backend="ok", *extra, native=True):
        fake = lambda name, mode, *more: shlex.join([sys.executable, "-B", str(self.dir / f"{name}.py"), mode, str(self.dir / f"{name}.log"), *more])
        command = [sys.executable, "-B", str(BRIDGE), "--engine", fake("engine", engine, *(["--native"] if native else [])), "--timeout", "2"]
        if backend:
            command += ["--backend", fake("backend", backend)]
        text = rows if isinstance(rows, str) else "".join(json.dumps(r) + "\n" for r in rows)
        done = subprocess.run([*command, *extra], input=text, text=True, capture_output=True, cwd=self.dir)
        return done, [json.loads(line) for line in done.stdout.splitlines()]

    def log(self, name):
        path = self.dir / f"{name}.log"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def assertStops(self, done):
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertTrue(done.stderr.startswith("ERROR"), done.stderr)

    def test_dependent_calls_are_replayed_from_the_same_case(self):
        case = {"id": "a", "calls": [call(SHA, "0x616263"), call(SHA, None)]}
        done, rows = self.drive([case])
        self.assertEqual(done.returncode, 0, done.stderr)
        # SHA-256("abc") is the FIPS 180-4 example.
        first = "0xba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        second = "0x" + sha(bytes.fromhex(first[2:])).hex()
        self.assertEqual([(r["status"], r["output"]) for r in rows], [("accepted", second)])
        sent = [run["rows"][0] for run in self.log("engine")]
        self.assertEqual([r["case"] for r in sent], [case] * 3)
        answers = [{**call(SHA, "0x616263"), "result": {"status": "done", "gasUsed": 1, "output": first}},
                   {**call(SHA, first), "result": {"status": "done", "gasUsed": 1, "output": second}}]
        self.assertEqual([r["natives"] for r in sent], [[], answers[:1], answers])

    def test_order_dedupe_and_stats_over_mixed_cases(self):
        stats = self.dir / "stats"
        rows = [{"id": "a", "calls": [call(SHA, "0xab"), call(IDENTITY, "0x01")]}, {"id": "b", "invalid": "NONCE_IS_TOO_LOW"},
                {"id": "c", "calls": [call(SHA, "0xab")]}, {"id": "d", "calls": [call(SHA, "0xab", gas=101), call(SHA, "0xab")]},
                {"id": "e", "calls": []}]
        done, replies = self.drive(rows, "ok", "ok", "--stats", str(stats))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(r["id"], r["status"]) for r in replies],
                         [("a", "accepted"), ("b", "invalid"), ("c", "accepted"), ("d", "accepted"), ("e", "accepted")])
        self.assertEqual(replies[1]["reason"], "NONCE_IS_TOO_LOW")
        self.assertEqual([[r["id"] for r in run["rows"]] for run in self.log("engine")], [list("abcde"), list("acd"), ["a", "d"]])
        self.assertEqual([[(r["address"], r["gas"], r["input"]) for r in run] for run in self.log("backend")],
                         [[(SHA, 100, "0xab"), (SHA, 101, "0xab")], [(IDENTITY, 100, "0x01")]])
        found = json.loads(stats.read_text())
        self.assertGreaterEqual(found.pop("seconds"), 0)
        self.assertEqual(found, {"cases": 5, "rounds": 3, "casesByRounds": {"1": 2, "2": 1, "3": 2},
                                 "requests": {SHA: 2, IDENTITY: 1}, "dedupeHits": 2})

    def test_halted_is_an_answer_but_a_backend_refusal_ends_the_case(self):
        rows = [{"id": "a", "calls": [call(SHA, "0x")]}, {"id": "b", "calls": []}]
        done, replies = self.drive(rows, backend="halted")
        self.assertEqual((done.returncode, [r["status"] for r in replies]), (0, ["accepted"] * 2), done.stderr)
        self.assertEqual(self.log("engine")[1]["rows"][0]["natives"], [{**call(SHA, "0x"), "result": {"status": "halted"}}])
        for status in ("unsupported", "error"):
            with self.subTest(status):
                done, replies = self.drive(rows, backend=status)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(replies[0], {"id": "a", "status": status, "reason": "precompile backend: why"})
                self.assertEqual(replies[1]["status"], "accepted")

    def test_round_limit_is_unsupported(self):
        # 63 answers need 64 rounds. One more call has no round left.
        chain = lambda n: [call(IDENTITY, f"0x{k:02x}") for k in range(n)]
        done, replies = self.drive([{"id": "a", "calls": chain(63)}, {"id": "b", "calls": chain(64)}], "ok", "ok", "--timeout", "50")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((replies[0]["status"], replies[0]["output"]), ("accepted", "0x3e"))
        self.assertEqual(replies[1], {"id": "b", "status": "unsupported", "reason": "precompile rounds"})
        self.assertEqual(len(self.log("engine")), 64)

    def test_child_faults_stop_the_run(self):
        rows = [{"id": "a", "calls": [call(SHA, "0x01")]}, {"id": "b", "calls": [call(SHA, "0x02")]}]
        for child, modes in (("engine", ("short", "swap", "twice", "garbage", "status", "crash", "hang", "stuck", "fields", "gas", "bool",
                                         "hex", "address")),
                             ("backend", ("short", "swap", "extra", "garbage", "crash", "hang", "over", "output", "nogas"))):
            for mode in modes:
                with self.subTest(child=child, mode=mode):
                    self.assertStops(self.drive(rows, **{child: mode})[0])

    def test_without_a_backend_the_engine_runs_without_native(self):
        rows = [{"id": "a", "calls": [call(SHA, "0x")]}]
        for native in (True, False):
            with self.subTest(native=native):
                done, replies = self.drive(rows, backend=None, native=native)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(replies, [{"id": "a", "status": "unsupported", "reason": "opcode 0xf1"}])
                self.assertEqual(self.log("engine")[-1], {"flags": [], "rows": rows})

    def test_bad_input_stops_before_any_child_runs(self):
        for name, text in {"not JSON": "x\n", "repeated id": '{"id":"a"}\n{"id":"a"}\n', "duplicate key": '{"id":"a","id":"b"}\n'}.items():
            with self.subTest(name):
                self.assertStops(self.drive(text)[0])
                self.assertEqual(self.log("engine"), [])
        done, _ = self.drive("")
        self.assertEqual((done.returncode, done.stdout, self.log("engine")), (0, "", []), done.stderr)


@unittest.skipUnless(LIBRARIES and all(REAL.values()), "Set TX_PYTHON, TX_DECODE, BEVM_TX and NATIVE_PRECOMPILE for the real run")
class Real(unittest.TestCase):
    def test_signed_transaction_hashes_twice(self):
        """The signed vector of tests/test_tx_vectors.json calls code that returns sha256(sha256(calldata))."""
        vectors = json.loads((ROOT / "tests/test_tx_vectors.json").read_text())["valid"]
        vector = next(v for v in vectors if v["name"] == "legacy EIP-155 call data")
        # CALLDATACOPY(0, 0, 3), then STATICCALL(gas, 2, 0, n, 0, 32) and POP for n = 3 and n = 32, then RETURN(0, 32).
        code = "0x6003600060003760206000600360006002" "5afa50" "60206000602060006002" "5afa50" "60206000f3"
        word = lambda n: f"0x{n:x}"
        row = {"id": "a", "fork": "Osaka", "txbytes": vector["txbytes"],
               "env": {"currentCoinbase": "0x" + "2a" * 20, "currentGasLimit": word(30_000_000), "currentNumber": "0x1",
                       "currentTimestamp": "0x3e8", "currentRandom": "0x0", "currentDifficulty": "0x0", "currentBaseFee": "0x7",
                       "currentExcessBlobGas": "0x0"},
               "pre": {vector["sender"]: {"nonce": "0x0", "balance": word(10**18), "code": "0x", "storage": {}},
                       "0x" + "11" * 20: {"nonce": "0x1", "balance": "0x0", "code": code, "storage": {}}}}
        engine = shlex.join([sys.executable, "-B", str(BRIDGE), "--engine", shlex.join([REAL["BEVM_TX"], "--native"]),
                             "--backend", shlex.quote(REAL["NATIVE_PRECOMPILE"]), "--timeout", "20"])
        done = subprocess.run([PYTHON, "-B", str(ROOT / "adapters/state/blood.py"), "--decoder", shlex.quote(REAL["TX_DECODE"]),
                               "--engine", engine], input=json.dumps(row) + "\n", text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        reply = json.loads(done.stdout)
        self.assertEqual((reply["status"], reply.get("success")), ("accepted", True), reply)
        self.assertEqual(reply["output"], "0x" + sha(sha(bytes.fromhex("00ff01"))).hex())
        # Intrinsic 21,000 + 4 + 2 * 16. Copy 18. Each call 17 + 100 warm + (60 + 12) + 2. Return 6.
        self.assertEqual(reply["gasUsed"], 21_036 + 18 + 2 * 191 + 6)


if __name__ == "__main__":
    unittest.main()
