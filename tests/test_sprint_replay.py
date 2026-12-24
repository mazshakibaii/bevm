"""The strict check in evidence/sprint/replay.sh must refuse anything but a whole, all-pass run.

Rows here are invented from the frozen manifest to test the check. They are not engine results.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "evidence/sprint/replay.sh"
CORPUS = Path(os.environ.get("S", Path.home() / "sprint")) / "corpus29"
BACKEND = {"cases": 64, "rounds": 2, "requests": {f"0x{n:040x}": 1 for n in [*range(1, 18), 256]}}


def lines(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


class Usage(unittest.TestCase):
    def test_existing_output_is_refused(self):
        with tempfile.TemporaryDirectory() as out:
            done = subprocess.run(["bash", SCRIPT, out], capture_output=True, text=True)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("exists", done.stderr)
            self.assertEqual(os.listdir(out), [])


@unittest.skipUnless((CORPUS / "manifest.jsonl").is_file(), "needs the frozen corpus in $S/corpus29")
class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = [json.loads(x) for x in (CORPUS / "manifest.jsonl").read_text().splitlines()]
        cls.pins = json.loads((ROOT / "evidence/osaka-corpus/summary.json").read_text())["sha256"]

    def check(self, change=lambda rows, summary, bridge: None, reseal=True):
        """Exit status and output of the check on an invented run after `change`. Reseal recomputes totals and digest."""
        rows = [{"key": r["key"], "caseId": r["caseId"], "status": "pass"} for r in self.manifest]
        summary, bridge = {"faults": [], "unreproducedFaults": 0, "class": {}}, [BACKEND]
        change(rows, summary, bridge)
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out)
        (out / "full.jsonl").write_text(lines(rows))
        expect = {r["caseId"]: r["expect"] for r in self.manifest}
        totals = {}
        for r in rows:
            totals.setdefault(expect.get(r["caseId"], "?"), Counter())[r["status"]] += 1
        digest = hashlib.sha256((out / "full.jsonl").read_bytes()).hexdigest() if reseal else "0" * 64
        summary = {"manifestCases": 14664, "selected": len(rows), "status": Counter(r["status"] for r in rows),
                   "expect": totals, "sha256": {**{k.split(".")[0]: v for k, v in self.pins.items()}, "results": digest},
                   **summary}
        (out / "full.json").write_text(json.dumps(summary))
        (out / "bridge.jsonl").write_text(lines(bridge))
        done = subprocess.run(["bash", SCRIPT, "--check", out], capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    def test_whole_run_passes(self):
        code, text = self.check()
        self.assertEqual(code, 0, text)

    def test_faults_are_refused(self):
        def swap(status, **more):
            return lambda rows, s, b: rows[7].update(status=status, **more)
        cases = {
            "truncated": lambda rows, s, b: rows.pop(),
            "repeated": lambda rows, s, b: rows.__setitem__(1, rows[0]),
            "foreign key": lambda rows, s, b: rows[3].update(key="0" * 64),
            "unsupported": swap("unsupported", **{"class": "unsupported", "actual": "CREATE", "expected": None}),
            "failed": swap("fail", **{"class": "wrong-exception", "actual": "X_Y", "expected": ["A_B"]}),
            "pass with a failure class": swap("pass", **{"class": "gas-used"}),
            "batch fault": lambda rows, s, b: s.update(unreproducedFaults=1),
            "other corpus": lambda rows, s, b: s.update(sha256={}),
            "no backend": lambda rows, s, b: b.__setitem__(0, {**BACKEND, "requests": {}}),
        }
        for name, change in cases.items():
            with self.subTest(name):
                code, text = self.check(change)
                self.assertEqual(code, 1, text)
                self.assertIn("REFUSED", text)

    def test_rows_must_match_their_summary(self):
        code, text = self.check(reseal=False)
        self.assertEqual(code, 1, text)
        self.assertIn("digest", text)


if __name__ == "__main__":
    unittest.main()
