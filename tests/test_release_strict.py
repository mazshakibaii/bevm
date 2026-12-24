"""tools/release/strict.py must not let a test that did not run look like a pass. The suites here are invented."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOD = """
import unittest
class Engine(unittest.TestCase):
    def test_a(self): pass
    def test_b(self): pass
"""


class Strict(unittest.TestCase):
    def run_suite(self, files, required=("test_x.Engine",), optional=None):
        """Exit status, text and report for a directory with these test files."""
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            (temp / "tests").mkdir()
            for name, text in files.items():
                (temp / "tests" / name).write_text(text)
            (temp / "policy.json").write_text(json.dumps({"required": list(required), "optional": optional or {}}))
            done = subprocess.run([sys.executable, "-B", ROOT / "tools/release/strict.py", "--tests", temp / "tests", "--policy",
                                   temp / "policy.json", "--out", temp / "out.json"], capture_output=True, text=True)
            out = temp / "out.json"
            return done.returncode, done.stdout + done.stderr, json.loads(out.read_text()) if out.exists() else None

    def refused(self, why, *args, **kwargs):
        code, text, report = self.run_suite(*args, **kwargs)
        self.assertEqual(code, 1, text)
        self.assertIn(why, text)
        self.assertIsNone(report, "a refused run must leave no report")

    def test_whole_run_passes(self):
        code, text, report = self.run_suite({"test_x.py": GOOD})
        self.assertEqual(code, 0, text)
        self.assertEqual(report, {"found": 2, "passed": 2, "required": {"test_x.Engine": 2}, "notRun": {}})

    def test_files_may_import_each_other_from_the_root(self):
        code, text, report = self.run_suite({"test_x.py": GOOD, "test_y.py": "from tests.test_x import GOOD\n" + GOOD, "helper.py": ""})
        self.assertEqual(code, 1, text)  # GOOD is not a name in test_x, so this import must be reached and fail.
        self.assertIn("cannot import name 'GOOD'", text)
        code, text, report = self.run_suite({"test_x.py": "VALUE = 1\n" + GOOD, "test_y.py": "from tests.test_x import VALUE\n" + GOOD})
        self.assertEqual((code, report and report["passed"]), (0, 4), text)

    def test_a_named_optional_test_may_skip_and_is_listed(self):
        extra = GOOD + "\nclass Bench(unittest.TestCase):\n    @unittest.skip('no binary')\n    def test_c(self): pass\n"
        code, text, report = self.run_suite({"test_x.py": extra}, optional={"test_x.Bench": "needs a benchmark"})
        self.assertEqual(code, 0, text)
        self.assertEqual((report["found"], report["passed"]), (3, 2))
        self.assertEqual(report["notRun"], {"test_x.Bench.test_c": "needs a benchmark"})

    def test_a_skip_is_refused(self):
        self.refused("test_x.Engine.test_b", {"test_x.py": GOOD.replace("def test_b", "@unittest.skip('unset')\n    def test_b")})

    def test_a_skip_inside_a_test_or_class_is_refused(self):
        self.refused("skipped", {"test_x.py": GOOD.replace("def test_b(self): pass", "def test_b(self): self.skipTest('unset')")})
        self.refused("test_x.Engine", {"test_x.py": GOOD + "    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('x')\n"})

    def test_a_required_class_cannot_be_optional(self):
        self.refused("test_x.Engine", {"test_x.py": GOOD}, optional={"test_x.Engine": "never"})

    def test_a_policy_that_requires_nothing_is_refused(self):
        self.refused("requires no class", {"test_x.py": GOOD}, required=())

    def test_a_missing_or_renamed_class_is_refused(self):
        self.refused("test_x.Engine", {"test_x.py": GOOD.replace("Engine", "Other")})
        self.refused("test_x.Engine", {})

    def test_a_stale_exception_is_refused(self):
        self.refused("test_x.Gone", {"test_x.py": GOOD}, optional={"test_x.Gone": "was removed"})

    def test_failures_and_load_errors_are_refused(self):
        self.refused("test_x.Engine.test_b", {"test_x.py": GOOD.replace("def test_b(self): pass", "def test_b(self): self.fail()")})
        self.refused("test_y", {"test_x.py": GOOD, "test_y.py": "import a_module_that_is_absent\n"})
        self.refused("test_x.Engine.test_b", {"test_x.py": GOOD.replace("def test_b(self): pass", """def test_b(self):
        with self.subTest(1): self.fail()""")})

    def test_an_expected_failure_is_refused(self):
        self.refused("test_x.Engine.test_b", {"test_x.py": GOOD.replace(
            "def test_b(self): pass", "@unittest.expectedFailure\n    def test_b(self): self.fail()")})

    def test_a_process_that_ends_early_is_refused(self):
        # Exit status 0 from the middle of a class is not a pass.
        self.refused("test_x.Engine.test_b", {"test_x.py": GOOD.replace("def test_b(self): pass",
                                                                       "def test_b(self): import os; os._exit(0)")})


if __name__ == "__main__":
    unittest.main()
