"""S03 frame checks at the JSONL seam. Expected values are literals from the handover, EIP-7939 and gas arithmetic.

Offline, the committed traces are checked. Set BEVM_FRAME and REVM_FRAME (adapters/replay.sh does) to also run the
executables.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "adapters"))
import compare

ENGINES = {"bevm": os.environ.get("BEVM_FRAME"), "revm": os.environ.get("REVM_FRAME")}
WORD = "0x" + "00" * 31
HIGH = "7f80" + "00" * 31
# id: (fork, code, gas, status, gas left, output)
CASES = {
    "exact-42": ("Osaka", "0x602a5f5260205ff3", 16, "success", 0, WORD + "2a"),
    "short-42": ("Osaka", "0x602a5f5260205ff3", 15, "exception", 0, "0x"),
    "revert-42": ("Osaka", "0x602a5f5260205ffd", 10000, "revert", 9984, WORD + "2a"),
    # PUSH0 2 + CLZ 5, then PUSH32 3 + CLZ 5. The return tail costs 2 + 6 + 3 + 2.
    "clz-exact": ("Osaka", "0x5f1e", 7, "success", 0, "0x"),
    "clz-short": ("Osaka", "0x5f1e", 6, "exception", 0, "0x"),
    "clz-zero": ("Osaka", "0x5f1e5f5260205ff3", 20, "success", 0, "0x" + "00" * 30 + "0100"),
    "clz-high-bit": ("Osaka", "0x" + HIGH + "1e5f5260205ff3", 21, "success", 0, WORD + "00"),
    "clz-prague": ("Prague", "0x5f1e", 10000, "exception", 0, "0x"),
}


def row(name, fork, code, gas):
    return json.dumps({"id": name, "fork": fork, "code": code, "gas": gas}) + "\n"


class Evidence(unittest.TestCase):
    def test_committed_traces_match_the_literals(self):
        rows = compare.load(ROOT / "evidence/S03/traces.jsonl")
        self.assertEqual(set(rows), set(CASES))
        for name, (*_, status, left, output) in CASES.items():
            for engine in ENGINES:
                with self.subTest(case=name, engine=engine):
                    got = rows[name][engine][-1]
                    self.assertEqual((got["status"], got["gasLeft"], got["output"]), (status, left, output))
            self.assertIsNone(compare.divergence(rows[name]["bevm"], rows[name]["revm"]))

    def test_first_divergence_names_the_step(self):
        a = [{"pc": 0, "op": "0x5f", "gas": 9}, {"pc": 1, "op": "0x1e", "gas": 7}, {"status": "success"}]
        b = [a[0], {**a[1], "gas": 6}, a[2]]
        self.assertEqual(compare.divergence(a, b), {"step": 1, "bevm": a[1], "revm": b[1]})
        self.assertEqual(compare.divergence(a, a[:2])["step"], 2)

    def test_unsupported_hides_nothing_before_it(self):
        # PUSH0 DUP1 STOP, from an engine without DUP1. It stops there, so only the steps up to there can be compared.
        steps = [{"pc": 0, "op": "0x5f", "gas": 9}, {"pc": 1, "op": "0x80", "gas": 7}]
        gap = {"status": "unsupported", "opcode": "0x80"}
        revm = [*steps, {"pc": 2, "op": "0x00", "gas": 4}, {"status": "success"}]
        self.assertIsNone(compare.divergence([*steps, gap], revm))
        wrong = [steps[0], {**steps[1], "gas": 6}, gap]
        self.assertEqual(compare.divergence(wrong, revm)["step"], 1)
        # REVM finished before BEVM reached the gap.
        self.assertEqual(compare.divergence([*steps, gap], [steps[0], {"status": "exception"}])["step"], 1)


class Gate(unittest.TestCase):
    """The replay's checks against canned engines. Nothing executes bytecode here."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        kit = map(json.loads, (ROOT / "parity/data/smoke.jsonl").read_text().splitlines())
        self.revm = {r["id"]: {"id": r["id"], **r["expected"]} for r in kit}
        self.bevm = dict(self.revm)

    def gap(self, name):
        return {"id": name, "status": "unsupported", "opcode": "0x80"}

    def engine(self, name, rows, code=0, step=None):
        """Answers with these rows whatever it is asked. `step` replaces the one traced step of dup-1."""
        out = "".join(json.dumps(r) + "\n" for r in rows.values())
        first = {"pc": 0, "op": "0x5f", "gas": 9}
        trace = "".join(json.dumps({"id": k, **(step if step and k == "dup-1" else first)}) + "\n" + json.dumps(r) + "\n"
                        for k, r in rows.items())
        path = self.root / name
        path.write_text(f"#!{sys.executable}\nimport sys\nsys.stdin.read()\n"
                        f"sys.stdout.write({trace!r} if '--trace' in sys.argv else {out!r})\nsys.exit({code})\n")
        path.chmod(0o755)
        return path

    def gate(self, bevm, revm=None):
        out = self.root / "logs"
        out.mkdir(exist_ok=True)
        revm = revm or self.engine("revm", self.revm)
        return subprocess.run([sys.executable, "-B", ROOT / "adapters/smoke.py", bevm, revm, out],
                              text=True, capture_output=True)

    def assertRejected(self, done, text):
        self.assertNotEqual(done.returncode, 0, done.stdout)
        self.assertIn(text, done.stdout + done.stderr)

    def test_full_agreement_passes(self):
        done = self.gate(self.engine("bevm", self.bevm))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout.count("Smoke: 235/235 passed. Missing 0.\nexit 0"), 2)
        self.assertIn("235 frames. 235 agrees\nexit 0", done.stdout)

    def test_an_unsupported_frame_is_rejected(self):
        for engines in ({"bevm": self.gap("dup-1")}, {"revm": self.gap("dup-1")}):
            rows = {e: self.engine(e, {**self.revm, **({"dup-1": engines[e]} if e in engines else {})})
                    for e in ENGINES}
            done = self.gate(rows["bevm"], rows["revm"])
            self.assertRejected(done, "Smoke: 234/235 passed")
            self.assertIn("got unsupported", done.stdout)

    def test_a_gap_in_both_engines_is_rejected(self):
        # They agree with each other here, so only the kit's expected value and the step verdict can object.
        rows = {**self.revm, "dup-1": self.gap("dup-1")}
        done = self.gate(self.engine("bevm", rows), self.engine("revm", rows))
        self.assertRejected(done, "1 unsupported by bevm and revm")
        self.assertEqual(done.stdout.count("Smoke: 234/235 passed"), 2)

    def test_a_wrong_result_is_rejected(self):
        for field, value in (("status", "exception"), ("gasLeft", 1), ("output", "0x01")):
            rows = {**self.bevm, "dup-1": {**self.bevm["dup-1"], field: value}}
            with self.subTest(field=field):
                self.assertNotEqual(rows["dup-1"], self.bevm["dup-1"])
                self.assertRejected(self.gate(self.engine("bevm", rows)), "FAIL dup-1")

    def test_a_shared_wrong_result_is_rejected(self):
        # Both engines agree on it, so the step comparison passes. The kit's literal must fail it.
        rows = {**self.revm, "dup-1": {**self.revm["dup-1"], "gasLeft": 1}}
        done = self.gate(self.engine("bevm", rows), self.engine("revm", rows))
        self.assertRejected(done, "FAIL dup-1")
        self.assertIn("235 agrees", done.stdout)

    def test_a_missing_row_is_rejected(self):
        rows = dict(self.bevm)
        del rows["dup-1"]
        self.assertRejected(self.gate(self.engine("bevm", rows)), "Missing 1")

    def test_an_engine_crash_is_an_infrastructure_error(self):
        crash = self.engine("crash", self.bevm, code=101)
        self.assertRejected(self.gate(crash), "Adapter exited with 101")
        self.assertRejected(self.gate(self.engine("bevm", self.bevm), crash), "Adapter exited with 101")
        self.assertRejected(self.gate(self.root / "absent"), "exit 2")

    def test_a_wrong_step_with_the_right_result_is_rejected(self):
        # The kit sees only the final result, so both smoke counts are 235.
        bevm = self.engine("bevm", self.bevm, step={"pc": 0, "op": "0x5f", "gas": 8})
        self.assertRejected(self.gate(bevm), "dup-1 first divergence")

    def test_comparison_errors_are_not_divergences(self):
        good = self.engine("good", self.revm)
        noise = self.root / "noise"
        noise.write_text("#!/bin/sh\ncat > /dev/null\necho '{'\n")
        noise.chmod(0o755)
        for bad in (self.engine("crash", self.revm, code=101), noise, self.root / "absent"):
            done = subprocess.run([sys.executable, "-B", ROOT / "adapters/compare.py", bad, good,
                                   ROOT / "parity/data/smoke.jsonl"], text=True, capture_output=True)
            self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
            self.assertIn("ERROR", done.stderr)


@unittest.skipUnless(all(ENGINES.values()), "native engines not supplied")
class Engines(unittest.TestCase):
    def run_engine(self, engine, text, *args):
        return subprocess.run([ENGINES[engine], *args], input=text, text=True, capture_output=True, timeout=60)

    def test_results(self):
        text = "".join(row(k, *v[:3]) for k, v in CASES.items())
        for engine in ENGINES:
            done = self.run_engine(engine, text)
            self.assertEqual(done.returncode, 0, done.stderr)
            got = [json.loads(line) for line in done.stdout.splitlines()]
            want = [{"id": k, "status": v[3], "gasLeft": v[4], "output": v[5]} for k, v in CASES.items()]
            self.assertEqual(got, want, engine)

    def test_frames_do_not_share_state(self):
        # The second frame reads nothing but its own empty stack.
        text = row("dirty", "Osaka", "0x602a5f52602a", 100) + row("fresh", "Osaka", "0x1e", 100)
        for engine in ENGINES:
            last = json.loads(self.run_engine(engine, text).stdout.splitlines()[1])
            self.assertEqual((last["status"], last["gasLeft"]), ("exception", 0), engine)

    def test_unsupported_is_not_an_evm_outcome(self):
        # SLOAD, ADDRESS and CALL need a host that the frame protocol does not supply.
        for engine, code, op in ((e, *c) for e in ENGINES
                                 for c in (("0x5f54", "0x54"), ("0x30", "0x30"), ("0x5f5f5f5f5f5f5ff1", "0xf1"))):
            done = self.run_engine(engine, row("x", "Osaka", code, 10000))
            self.assertEqual(json.loads(done.stdout), {"id": "x", "status": "unsupported", "opcode": op}, engine)
            self.assertIn("unsupported", done.stderr)

    def test_every_opcode_is_classified(self):
        # Assignment comes from the frozen catalogue. The host set is the stated limit of the frame protocol, and both
        # engines must report exactly that set. Seven zeros let every other opcode finish, except a jump to 0.
        catalogue = json.loads((ROOT / "parity/data/opcodes.json").read_text())
        assigned = {int(r["byte"], 16) for r in catalogue if r["dispatch"]}
        self.assertEqual(len(catalogue), 256)
        host = {*range(0x30, 0x35), 0x3a, 0x3b, 0x3c, *range(0x3f, 0x4b), 0x54, 0x55, 0x5c, 0x5d, *range(0xa0, 0xa5),
                0xf0, 0xf1, 0xf2, 0xf4, 0xf5, 0xfa, 0xff}
        text = "".join(row(str(op), "Osaka", f"0x5f5f5f5f5f5f5f{op:02x}", 10**6) for op in range(256))
        results = {}
        for engine in ENGINES:
            rows = [json.loads(line) for line in self.run_engine(engine, text).stdout.splitlines()]
            status = {int(r["id"]): r["status"] for r in rows}
            self.assertEqual({op for op, s in status.items() if s == "unsupported"}, host, engine)
            self.assertEqual({status[op] for op in set(range(256)) - assigned}, {"exception"}, engine)
            results[engine] = rows
        self.assertEqual(results["bevm"], results["revm"])

    def test_bad_input_fails_the_run(self):
        good = row("x", "Osaka", "0x00", 1)
        for bad in (good.replace("Osaka", "Cancun"), good.replace("0x00", "0x0"), good.replace("0x00", "0xzz"),
                    good.replace(": 1}", ": -1}"),
                    good.replace("}", ', "expected": {}}'), "{\n"):
            for engine in ENGINES:
                done = self.run_engine(engine, bad)
                self.assertNotEqual(done.returncode, 0, (engine, bad))
                self.assertEqual(done.stdout, "", (engine, bad))


if __name__ == "__main__":
    unittest.main()
