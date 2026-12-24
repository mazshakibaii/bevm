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
import time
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
    out.write(json.dumps({"flags": flags, "rows": [] if mode == "quiet" else [json.loads(x) for x in lines]}) + "\\n")
if mode == "hang":
    import time; time.sleep(30)
def reply(row):
    if flags != ["--native"]:
        return {"id": row["id"], "status": "unsupported", "reason": "opcode 0xf1"}
    case, last = row["case"], "0x"
    assert row["id"] == case["id"] and set(row) == {"id", "natives", "case"}
    if case.get("invalid"):
        return {"id": row["id"], "status": "invalid", "reason": case["invalid"]}
    if mode == "forget":
        row["natives"][1:] = []
    known = {(n["address"], n["gas"], n["input"]): n["result"] for n in row["natives"]}
    assert len(known) == len(row["natives"]), "repeated answer"
    for call in case["calls"]:
        want = dict(call, input=last if call["input"] is None else call["input"])
        found = known.get((want["address"], want["gas"], want["input"]))
        if not found or mode == "stuck":
            bad = {"fields": {"extra": 1}, "gas": {"gas": 16777217}, "bool": {"gas": True}, "hex": {"input": "0x0"}, "address": {"address": "0x04"}}
            return {"id": row["id"], "status": "pending", "request": {**want, **bad.get(mode, {})}}
        last = found.get("output", "0x")
    return {"id": row["id"], "status": "accepted", "output": last, "gasUsed": 21000, "success": True, "logs": [], "post": {}}
out = [json.dumps(reply(json.loads(x))) for x in lines]
out = {"short": out[1:], "swap": out[::-1], "twice": out + out[:1], "garbage": ["garbage"], "status": ['{"id":"a","status":"odd"}'] + out[1:]}.get(mode, out)
print("\\n".join(out))
sys.exit(3 if mode == "crash" else 0)
"""
BACKEND = """
import json, sys
mode, log = sys.argv[1:]
rows = [json.loads(x) for x in sys.stdin.read().splitlines()]
with open(log, "a") as out:
    out.write(json.dumps([r["id"] for r in rows] if mode == "quiet" else rows) + "\\n")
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
    if row["address"].endswith("4"):
        out = data
    else:
        import hashlib; out = hashlib.sha256(data).digest()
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
        fake = lambda name, mode, *more: shlex.join([sys.executable, "-I", "-S", "-B", str(self.dir / f"{name}.py"), mode, str(self.dir / f"{name}.log"), *more])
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

    def test_answer_limit_is_the_engine_limit(self):
        # docs/precompiles.md: 1,024 answers in a case. One more request ends only the case that makes it.
        chain = lambda n: [call(IDENTITY, f"0x{k:04x}") for k in range(n)]
        rows = [{"id": "a", "calls": chain(1024)}, {"id": "b", "calls": chain(1025)}]
        done, replies = self.drive(rows, "quiet", "ok", "--timeout", "110")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((replies[0]["status"], replies[0]["output"]), ("accepted", "0x03ff"))
        self.assertEqual(replies[1], {"id": "b", "status": "unsupported", "reason": "precompile rounds"})
        # The refused request never reaches the backend.
        self.assertEqual(sum(len(rows) for rows in self.log("backend")), 1024)

    def test_an_answer_to_another_request_is_no_progress(self):
        # The engine drops the answer and asks for the same call again, on the second call of the case.
        for mode in ("stuck", "forget"):
            with self.subTest(mode):
                done, _ = self.drive([{"id": "a", "calls": [call(SHA, "0x01"), call(SHA, "0x02")]}], mode)
                self.assertStops(done)
                self.assertIn("asked again for an answered request of a", done.stderr)

    def test_the_deadline_covers_all_rounds(self):
        # Each round is far below the limit. Together they are over it.
        rows = [{"id": "a", "calls": [call(IDENTITY, f"0x{k:04x}") for k in range(1024)]}]
        start = time.monotonic()
        done, _ = self.drive(rows, "quiet", "ok", "--timeout", "1")
        self.assertStops(done)
        self.assertIn("timeout", done.stderr)
        self.assertLess(time.monotonic() - start, 5)
        self.assertGreater(len(self.log("backend")), 1)

    def test_byte_limit_is_unsupported(self):
        # Identity counts 4 MiB of input and 4 MiB of output, so 8 calls fill 64 MiB exactly and the ninth is over.
        calls = [call(IDENTITY, "0x" + f"{k:02x}" * (4 << 20)) for k in range(9)]
        done, replies = self.drive([{"id": "a", "calls": calls}], "quiet", "quiet", "--timeout", "50")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(replies, [{"id": "a", "status": "unsupported", "reason": "precompile bytes"}])
        self.assertEqual(len(self.log("backend")), 9)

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


@unittest.skipUnless(REAL["BEVM_TX"] and REAL["NATIVE_PRECOMPILE"], "Set BEVM_TX and NATIVE_PRECOMPILE for the real engine")
class RealEngine(unittest.TestCase):
    SENDER, TARGET, COINBASE = "0x" + "aa" * 20, "0x" + "11" * 20, "0x" + "2a" * 20

    def case(self, n):
        """Store the 32-byte counter k at 0, call identity on it, for k = n down to 1. Then return the last output."""
        # PUSH2 n; loop: JUMPDEST DUP1 PUSH0 MSTORE; STATICCALL(gas, 4, 0, 32, 32, 32) POP; k - 1; loop while not 0.
        code = f"0x61{n:04x}5b805f5260206020" "60205f60045afa50" "6001900380600357" "60206020f3"
        word = lambda v: f"0x{v:x}"
        return {"id": f"n{n}", "fork": "Osaka",
                "env": {"currentCoinbase": self.COINBASE, "currentGasLimit": word(30_000_000), "currentNumber": "0x1",
                        "currentTimestamp": "0x3e8", "currentRandom": "0x0", "currentDifficulty": "0x0", "currentBaseFee": "0x7",
                        "currentExcessBlobGas": "0x0"},
                "pre": {self.SENDER: {"nonce": "0x0", "balance": word(10**18), "code": "0x", "storage": {}},
                        self.TARGET: {"nonce": "0x1", "balance": "0x0", "code": code, "storage": {}}},
                "tx": {"type": 0, "sender": self.SENDER, "nonce": "0x", "gasLimit": "0x989680", "to": self.TARGET, "value": "0x", "data": "0x",
                       "maxFeePerGas": "0x0a", "maxPriorityFeePerGas": "0x0a", "accessList": []}}

    def engine(self, rows):
        done = subprocess.run([REAL["BEVM_TX"], "--native"], input="".join(json.dumps(r) + "\n" for r in rows), text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [json.loads(line) for line in done.stdout.splitlines()]

    def bridge(self, rows, *extra):
        done = subprocess.run([sys.executable, "-B", str(BRIDGE), "--engine", shlex.join([REAL["BEVM_TX"], "--native"]),
                               "--backend", shlex.quote(REAL["NATIVE_PRECOMPILE"]), "--timeout", "55", *extra],
                              input="".join(json.dumps(r) + "\n" for r in rows), text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [json.loads(line) for line in done.stdout.splitlines()]

    def test_the_engine_stops_at_its_own_answer_limit(self):
        full, over = self.bridge([self.case(1024), self.case(1025)])
        self.assertEqual((full["status"], full.get("success"), full.get("output")), ("accepted", True, "0x" + f"{1:064x}"), full)
        # The engine refuses the 1,025th request itself, so the reason is not the bridge's.
        self.assertEqual((over["status"], over["reason"]), ("unsupported", "opcode 0xfa"))

    def test_an_answer_that_does_not_match_is_not_used(self):
        case = self.case(1)
        ask = lambda natives: self.engine([{"id": case["id"], "natives": natives, "case": case}])[0]
        pending = ask([])
        self.assertEqual(pending["status"], "pending")
        want = pending["request"]
        self.assertEqual((want["address"], want["input"]), (IDENTITY, "0x" + f"{1:064x}"))
        good = {**want, "result": {"status": "done", "gasUsed": 18, "output": want["input"]}}
        self.assertEqual(ask([good])["status"], "accepted")
        for field, value in (("address", SHA), ("gas", want["gas"] - 1), ("input", want["input"][:-1] + "2")):
            with self.subTest(field):
                self.assertEqual(ask([{**good, field: value}]), pending)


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
