"""S02 falsification checks at the command line. Statuses are synthetic, no engine runs here."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/S02"
MANIFEST = EVIDENCE / "osaka-transaction.jsonl"
GATE = ROOT / "tools/repro/gate.py"

# Emits the untouched kit's expected values. It tests transport only and proves nothing about a VM.
ECHO = """import json,sys
want={r["id"]:r["expected"] for r in map(json.loads,open(sys.argv[1]))}
for line in sys.stdin:
    name=json.loads(line)["id"]
    print(json.dumps({"id":name,**want[name]}))
"""


def run(*args):
    return subprocess.run([sys.executable, "-B", *map(str, args)], text=True, capture_output=True)


class Falsify(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.results = self.root / "results.jsonl"
        self.keys = [json.loads(line)["key"] for line in MANIFEST.read_text().splitlines()]

    def gate(self, rows, fixtures=EVIDENCE / "fixtures", manifest=MANIFEST):
        self.results.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return run(GATE, "score", manifest, fixtures, self.results)

    def passing(self):
        return [{"key": k, "status": "pass"} for k in self.keys]

    def assertExit(self, result, code, text):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertIn(text, result.stdout + result.stderr)

    def test_complete_control_passes(self):
        self.assertEqual(len(self.keys), 94)
        self.assertExit(self.gate(self.passing()), 0, "94/94")

    def test_missing_result_fails(self):
        self.assertExit(self.gate(self.passing()[1:]), 1, "'missing': 1")

    def test_duplicate_result_is_an_error(self):
        rows = self.passing()
        self.assertExit(self.gate(rows + rows[:1]), 2, "duplicate result")

    def test_unsupported_result_fails(self):
        rows = self.passing()
        rows[0]["status"] = "unsupported"
        self.assertExit(self.gate(rows), 1, "'unsupported': 1")

    def test_changed_expected_output_is_an_error(self):
        copy = self.root / "fixtures"
        shutil.copytree(EVIDENCE / "fixtures", copy)
        row = json.loads(MANIFEST.read_text().splitlines()[0])
        path = copy / row["json_path"]
        cases = json.loads(path.read_text())
        cases[row["id"]]["result"]["Osaka"]["exception"] = "TransactionException.NONCE_OVERFLOW"
        path.write_text(json.dumps(cases))
        self.assertExit(self.gate(self.passing(), copy), 2, "Fixture content differs")

    def test_shortened_selection_is_an_error(self):
        # The kit's scorer accepts this by design. The frozen digest has to catch it.
        short = self.root / "short.jsonl"
        short.write_text(MANIFEST.read_text().splitlines()[0] + "\n")
        result = self.gate(self.passing()[:1], manifest=short)
        self.assertExit(run(ROOT / "parity/tools/parity.py", "score", short, self.results), 0, "1/1")
        self.assertExit(result, 2, "Manifest differs")

    def test_changed_frame_expectation_fails(self):
        original = ROOT / "parity/data/smoke.jsonl"
        echo = self.root / "echo.py"
        echo.write_text(ECHO)
        kit = self.root / "parity"
        shutil.copytree(ROOT / "parity", kit)
        smoke = lambda: run(kit / "tools/parity.py", "smoke", "--", sys.executable, echo, original)
        self.assertExit(smoke(), 0, "235/235")
        rows = [json.loads(line) for line in original.read_text().splitlines()]
        row = next(r for r in rows if r["id"] == "exact-42")
        self.assertTrue(row["expected"]["output"].endswith("2a"))
        row["expected"]["output"] = row["expected"]["output"][:-2] + "2b"
        (kit / "data/smoke.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertExit(smoke(), 1, "234/235")


if __name__ == "__main__":
    unittest.main()
