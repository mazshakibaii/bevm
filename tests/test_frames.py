"""S03 frame checks at the JSONL seam. Expected values are literals from the handover, EIP-7939 and gas arithmetic.

Offline, the committed traces are checked. Set BEVM_FRAME and REVM_FRAME (adapters/replay.sh does) to also run the
executables.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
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
        # SLOAD needs a host that the frame protocol does not supply. ADD is only missing from BEVM.
        for engine, code, op in (("bevm", "0x5f54", "0x54"), ("revm", "0x5f54", "0x54"), ("bevm", "0x5f5f01", "0x01")):
            done = self.run_engine(engine, row("x", "Osaka", code, 10000))
            self.assertEqual(json.loads(done.stdout), {"id": "x", "status": "unsupported", "opcode": op}, engine)
            self.assertIn("unsupported", done.stderr)

    def test_every_opcode_is_classified(self):
        # Assignment comes from the frozen catalogue. The handled and host sets are this slice's stated scope.
        catalogue = json.loads((ROOT / "parity/data/opcodes.json").read_text())
        assigned = {int(r["byte"], 16) for r in catalogue if r["dispatch"]}
        self.assertEqual(len(catalogue), 256)
        handled = {0x00, 0x19, 0x1e, 0x52, *range(0x5f, 0x80), 0xf3, 0xfd}
        host = {*range(0x30, 0x35), 0x3a, 0x3b, 0x3c, *range(0x3f, 0x4b), 0x54, 0x55, 0x5c, 0x5d, *range(0xa0, 0xa5),
                0xf0, 0xf1, 0xf2, 0xf4, 0xf5, 0xfa, 0xff}
        text = "".join(row(str(op), "Osaka", f"0x5f5f5f5f5f5f5f{op:02x}", 10**6) for op in range(256))
        for engine, missing in (("bevm", assigned - handled), ("revm", host)):
            rows = [json.loads(line) for line in self.run_engine(engine, text).stdout.splitlines()]
            status = {int(r["id"]): r["status"] for r in rows}
            self.assertEqual({op for op, s in status.items() if s == "unsupported"}, missing, engine)
            self.assertEqual({status[op] for op in set(range(256)) - assigned}, {"exception"}, engine)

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
