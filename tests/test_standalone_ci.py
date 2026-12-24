"""What keeps the standalone checks honest: the counts CI accepts, the refusals, and the place of the steps in the workflow."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/release"))
import standalone_check as check

SCRIPT = ROOT / "tools/release/standalone.sh"


class Corpus(unittest.TestCase):
    """An invented corpus of three cases. The real one has its own pinned counts."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.manifest = [{"caseId": c, "key": "k" + c, "expect": e} for c, e in (("a", "accepted"), ("b", "accepted"), ("c", "invalid"))]
        self.rows = [{"caseId": r["caseId"], "key": r["key"], "status": "pass"} for r in self.manifest]

    def problems(self, rows=None, **summary):
        def dump(name, values):
            (self.dir / name).write_text("".join(json.dumps(v) + "\n" for v in values))
            return hashlib.sha256((self.dir / name).read_bytes()).hexdigest()
        digests = {"manifest": dump("manifest.jsonl", self.manifest), "inputs": "1", "oracle": "2"}
        results = dump("full.jsonl", self.rows if rows is None else rows)
        whole = {"manifestCases": 3, "selected": 3, "status": {"pass": 3}, "class": {}, "faults": [], "unreproducedFaults": 0,
                 "expect": {"accepted": {"pass": 2}, "invalid": {"pass": 1}}, "sha256": {**digests, "results": results}}
        (self.dir / "full.json").write_text(json.dumps({**whole, **summary}))
        pins = {"totals": {"accepted": 2, "invalid": 1}, "sha256": {k + ".jsonl": v for k, v in digests.items()}}
        return check.corpus(self.dir, self.dir / "manifest.jsonl", pins)

    def test_a_whole_pass_is_accepted(self):
        self.assertEqual(self.problems(), [])

    def test_every_other_result_is_refused(self):
        a, b, c = self.rows
        for name, rows in (("missing", [a, b]), ("repeated", [a, b, b]), ("extra", [a, b, c, {**c, "caseId": "d"}]), ("empty", []),
                           ("other key", [a, b, {**c, "key": "ka"}]), ("detail", [a, b, {**c, "class": "gas-used"}]),
                           *((s, [a, b, {**c, "status": s}]) for s in ("fail", "unsupported", "error", "crash", "timeout"))):
            with self.subTest(name):
                self.assertTrue(self.problems(rows))

    def test_a_summary_that_disagrees_is_refused(self):
        for change in ({"selected": 2}, {"status": {"pass": 2, "unsupported": 1}}, {"faults": [{}]}, {"unreproducedFaults": 1},
                       {"class": {"gas-used": 1}}, {"expect": {"accepted": {"pass": 3}}}, {"sha256": {}}):
            with self.subTest(change):
                self.assertTrue(self.problems(**change))

    def test_the_committed_totals_are_the_whole_corpus(self):
        self.assertEqual(json.loads(check.PINS.read_text())["totals"]["accepted"], 13849)
        self.assertEqual(json.loads(check.PINS.read_text())["totals"]["invalid"], 815)


class Counts(unittest.TestCase):
    def test_only_a_positive_count_on_the_last_line_is_a_pass(self):
        self.assertEqual(check.passed("building\nok 12 passed\n"), 12)
        for log in ("", "ok 0 passed\n", "ok 12 passed\nskipped 1\n", "ok 12 passed, 1 skipped\n", "12 passed\n", "not ok 3 passed\n"):
            with self.subTest(log), self.assertRaises(ValueError):
                check.passed(log)


class Refusals(unittest.TestCase):
    def test_it_refuses_before_it_builds(self):
        with tempfile.TemporaryDirectory() as temp:
            new = str(Path(temp) / "new")
            for args, why in (([], "Usage"), ([new], "Usage"), ([new, "--fast", temp], "Usage"), ([temp, "--prepared", temp], "exists"),
                              ([str(ROOT / "new"), "--prepared", temp], "outside"), ([new, "--prepared", temp], "prepare.sh")):
                with self.subTest(args):
                    done = subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn(why, done.stderr)
                    self.assertFalse(Path(new).exists())


class Workflow(unittest.TestCase):
    """The standalone steps belong to the native job, which the release gate requires."""

    def setUp(self):
        text = (ROOT / ".github/workflows/boat.yml").read_text()
        self.jobs = {m[1]: m[2] for m in re.finditer(r"^  ([a-z]+):\n((?:(?:    .*)?\n)+)", text.split("\njobs:\n")[1], re.M)}

    def test_the_native_job_runs_it_and_cannot_hide_a_failure(self):
        steps = re.split(r"^      - ", self.jobs["native"], flags=re.M)
        found = [i for i, s in enumerate(steps) if "tools/release/standalone.sh" in s]
        self.assertEqual(len(found), 1)
        step = steps[found[0]]
        self.assertGreater(found[0], next(i for i, s in enumerate(steps) if "tools/release/verify.sh" in s))
        self.assertNotIn("continue-on-error", self.jobs["native"])
        self.assertNotIn("||", step)
        self.assertNotRegex(step, r"(?m)^ +if:")

    def test_the_host_keeps_its_security_settings(self):
        self.assertNotIn("sysctl", "".join(self.jobs.values()))

    def test_the_gate_needs_the_native_job(self):
        self.assertIn("needs: [verify, native]", self.jobs["gate"])


if __name__ == "__main__":
    unittest.main()
