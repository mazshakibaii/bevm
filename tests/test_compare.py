"""adapters/compare.py with invented engines: the untraced result, which is the fast path in Blood, is compared too.

Each engine is a small script that answers one frame. It can answer differently with and without --trace.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
STEP = {"id": "f", "pc": 0, "op": "0x00", "gas": 9, "depth": 0, "top": None, "memory": 0}
GOOD = {"id": "f", "status": "success", "gasLeft": 9, "output": "0x"}
UNSUPPORTED = {"id": "f", "status": "unsupported", "opcode": "0x54"}
ENGINE = """#!{python}
import json, sys
sys.stdin.read()
for row in {traced!r} if "--trace" in sys.argv else {plain!r}:
    print(json.dumps(row))
sys.exit({code} if "--trace" not in sys.argv else 0)
"""


def engine(end=GOOD, plain=None, code=0):
    """`end` is the last traced row. `plain` replaces the untraced rows."""
    traced = [STEP, {**end, "halt": "Stop"} if end is GOOD else end]
    return ENGINE.format(python=sys.executable, traced=traced, plain=[end] if plain is None else plain, code=code)


class Untraced(unittest.TestCase):
    def compare(self, bevm, revm):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            for name, text in (("bevm", bevm), ("revm", revm)):
                (temp / name).write_text(text)
                (temp / name).chmod(0o755)
            (temp / "frames").write_text(json.dumps({"id": "f", "fork": "Osaka", "code": "0x00", "gas": 9}) + "\n")
            done = subprocess.run([sys.executable, "-B", ROOT / "adapters/compare.py", temp / "bevm", temp / "revm", temp / "frames",
                                   "--out", temp / "out"], capture_output=True, text=True)
            return done.returncode, done.stdout + done.stderr, (temp / "out").read_text() if (temp / "out").exists() else ""

    def test_equal_results_agree_and_the_trace_file_keeps_its_shape(self):
        code, text, saved = self.compare(engine(), engine())
        self.assertEqual(code, 0, text)
        self.assertIn("1 frames. 1 agrees", text)
        self.assertEqual(set(json.loads(saved)), {"id", "bevm", "revm"})
        self.assertEqual(len(json.loads(saved)["bevm"]), 2)

    def test_a_fault_outside_the_trace_diverges(self):
        for change in ({"gasLeft": 8}, {"output": "0x00"}, {"status": "revert"}):
            wrong = engine(plain=[{**GOOD, **change}])
            for pair in ((wrong, engine()), (engine(), wrong)):
                with self.subTest(change=change, bevm=pair[0] is wrong):
                    code, text, _ = self.compare(*pair)
                    self.assertEqual(code, 1, text)
                    self.assertEqual(text.count(" first divergence "), 1, text)
                    self.assertIn("untraced", text)

    def test_the_same_fault_in_both_engines_still_differs_from_the_trace(self):
        wrong = engine(plain=[{**GOOD, "gasLeft": 8}])
        self.assertEqual(self.compare(wrong, wrong)[0], 1)

    def test_unsupported_frames_are_checked_without_the_trace(self):
        same = engine(UNSUPPORTED)
        self.assertEqual(self.compare(same, same)[0], 3)
        self.assertEqual(self.compare(same, engine())[0], 3)
        # Unsupported in the trace, but a result, a rejection or another opcode without it.
        for plain in (GOOD, {**GOOD, "status": "exception", "gasLeft": 0}, {**UNSUPPORTED, "opcode": "0x55"}):
            with self.subTest(plain=plain):
                self.assertEqual(self.compare(engine(UNSUPPORTED, plain=[plain]), same)[0], 1)
        # And a result in the trace that becomes unsupported.
        self.assertEqual(self.compare(engine(plain=[UNSUPPORTED]), engine())[0], 1)

    def test_a_failed_untraced_run_is_an_error_and_not_a_result(self):
        for bad in (engine(plain=[]), engine(plain=[GOOD, GOOD]), engine(plain=[STEP]), engine(code=7),
                    engine(plain=[{**GOOD, "id": "other"}])):
            code, text, _ = self.compare(bad, engine())
            self.assertEqual(code, 2, text)
            self.assertIn("ERROR", text)


if __name__ == "__main__":
    unittest.main()
