"""Tests for run.py. The program and the clock are fakes, so nothing is timed here."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("state_tree_run", Path(__file__).resolve().parent / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        (self.temp / "program").write_text("x")
        self.ns = {("10000", "whole"): 1000, ("10000", "tree"): 100, ("10000", "again"): 100,
                   ("1000000", "whole"): 9000, ("1000000", "tree"): 130, ("1000000", "again"): 130}
        self.spoil = lambda reply: reply

        def fake(argv, capture_output, timeout):
            count = int(argv[1])
            sizes = {s: {"root": "0x" + s, **{c: [self.ns[s, c]] * count for c in run.CELLS}} for s in argv[2:]}
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.spoil({"blocks": count, "sizes": sizes})).encode(), stderr=b"")

        ticks = {"cpu0": (0, 1, 0), "cpu3": (0, 1, 0)}
        for target, name, new in ((run.subprocess, "run", fake), (run.shared, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}),
                                  (run.shared, "ticks", lambda: ticks), (run.shared, "commit", lambda: {"commit": None}),
                                  (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *args):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main(list(args) or [str(self.temp / "program"), str(self.temp / "out.json")])
        self.said = said.getvalue()
        out = self.temp / "out.json"
        return code, json.loads(out.read_text()) if out.exists() else None

    def test_a_clean_run_keeps_every_sample_and_answers_the_question(self):
        code, got = self.go()
        self.assertEqual((code, got["status"], got["claim"]), (0, "valid", True))
        self.assertEqual([len(p["1000000"]["tree"]) for p in got["processes"]], [36] * 3)
        self.assertEqual([x["ratio"] for x in got["ratios"].values()], [1.3, 9, 0.1, 0.0144, 1, 1])

    def test_a_tree_that_takes_twice_as_long_refutes_the_claim(self):
        self.ns["1000000", "tree"] = self.ns["1000000", "again"] = 200
        code, got = self.go()
        self.assertEqual((code, got["status"], got["claim"]), (0, "valid", False))

    def test_equal_cells_with_other_times_decide_nothing(self):
        self.ns["1000000", "again"] = 120
        code, got = self.go()
        self.assertEqual((code, got["status"], got["claim"]), (1, "inconclusive", None))

    def test_a_missing_sample_ends_the_run(self):
        def spoil(reply):
            reply["sizes"]["1000000"]["tree"].pop()
            return reply
        self.spoil = spoil
        code, got = self.go()
        self.assertEqual((code, got["status"]), (1, "invalid"))
        self.assertIn("a sample is missing", got["error"])

    def test_a_check_shows_no_time(self):
        self.assertEqual(self.go("--check-only", str(self.temp / "program")), (0, None))
        self.assertNotRegex(self.said, "130|9000")

    def test_results_are_never_overwritten(self):
        (self.temp / "out.json").write_text("{}")
        self.assertEqual(self.go(), (1, {}))


if __name__ == "__main__":
    unittest.main()
