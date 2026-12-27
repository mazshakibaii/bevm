"""Tests for run.py. The programs and the clock are fakes, so nothing is timed here."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location(f"signatures_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run, cases = load("run"), load("cases")
KEY = b"\x07" * 64


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp, self.now, self.log = Path(temp.name), 10**9, []
        self.ns = {"old": 2_000_000, "crate": 1_000_000, "ours": 1_990_000, "v3": 1_592_000}
        self.answer = lambda program, text: text
        for name in ("bin", "cases"):
            (self.temp / name).mkdir()
        for program in (*run.PROGRAMS, "archive"):
            (self.temp / "bin" / program).write_text(program)
        for name, (total, keys) in run.COUNTS.items():
            rows = [bytes(97) + (b"\1" + KEY if i < keys else bytes(65)) for i in range(total)]
            (self.temp / f"cases/{name}.bin").write_bytes(b"".join(rows))

        def fake(argv, input, capture_output, timeout):
            program = Path(argv[0]).name
            if argv[1] == "check":
                return SimpleNamespace(returncode=0, stdout=self.answer(program, run.answers(input)))
            n = int(argv[1])
            self.log.append(program)
            self.now += self.ns[program] * n + 1
            line = {"elapsedNs": self.ns[program] * n, "iterations": n, "signatures": 256}
            return SimpleNamespace(returncode=0, stdout=json.dumps(line).encode())

        for target, name, new in ((run.subprocess, "run", fake), (run.time, "monotonic_ns", lambda: self.now),
                                  (run.shared, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}),
                                  (run.shared, "commit", lambda: {"commit": None}), (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *options, out="out"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main([*options, str(self.temp), str(self.temp / out)])
        self.said = said.getvalue()
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_each_ratio_is_the_first_program_over_the_second(self):
        code, got = self.go()
        self.assertEqual((code, got["status"]), (0, "valid"))
        found = got["runs"][0]["comparison"]
        self.assertEqual({k: x["ratio"] for k, x in found.items()}, {"ours/old": 0.995, "crate/old": 0.5, "ours/crate": 1.99, "v3/old": 0.796, "v3/ours": 0.8})
        self.assertEqual({len(x["pairs"]) for x in found.values()}, {36})
        self.assertEqual(got["verdicts"], {"ours/old": "no difference that counts", "crate/old": "faster", "ours/crate": "slower",
                                           "v3/old": "faster", "v3/ours": "faster"})
        # AB in the first round and BA in the second, after a control with only the second program of each comparison.
        self.assertEqual(self.log[-360:-340], ["ours", "old", "crate", "old", "ours", "crate", "v3", "old", "v3", "ours",
                                                "old", "ours", "old", "crate", "crate", "ours", "old", "v3", "ours", "v3"])
        self.assertEqual(self.log[-720:-710], ["old"] * 4 + ["crate"] * 2 + ["old"] * 2 + ["ours"] * 2)

    def test_a_wrong_answer_stops_before_any_time(self):
        self.answer = lambda program, text: text.replace(b"0 ", b"1 ", 1) if program == "ours" else text
        code, got = self.go()
        self.assertEqual((code, got, self.log), (1, None, []))
        self.assertIn("ours edge: line 97", self.said)

    def test_a_check_runs_no_batch(self):
        self.assertEqual((self.go("--check-only"), self.log), ((0, None), []))

    def test_a_program_that_changes_makes_the_run_invalid(self):
        save = run.shared.run_once

        def change(*args):
            (self.temp / "bin/old").write_text("another")
            return save(*args)
        with mock.patch.object(run.shared, "run_once", change):
            code, got = self.go()
        self.assertEqual((code, got["status"]), (1, "invalid"))

    def test_a_verdict_needs_the_whole_interval(self):
        self.assertEqual([run.verdict(*x) for x in ((0.95, 0.979), (0.95, 0.98), (1.02, 1.1), (1.021, 1.1))],
                         ["faster", "no difference that counts", "no difference that counts", "slower"])


class Cases(unittest.TestCase):
    def test_the_plain_integers_know_the_curve(self):
        # Twice the generator, as every table of the curve's points has it.
        double = (0xC6047F9441ED7D6D3045406E95C07CD85C778E4B8CEF3CA7ABAC09B95C709EE5, 0x1AE168FEA63DC339A3C58419466CEAEEF7F632653266D0E1236431A950CFE52A)
        self.assertEqual((cases.mul(2, cases.G), cases.add(cases.G, cases.G), cases.mul(cases.N, cases.G)), (double, double, None))
        z, r, s, parity = cases.sign(1, 2, 3)
        self.assertEqual(cases.recover(z, r, s, parity), double)
        self.assertNotEqual(cases.recover(z, r, s, 1 - parity), double)
        self.assertEqual([cases.recover(z, *x) for x in ((0, s, 0), (r, cases.N, 0), (r, s, 2))], [None] * 3)


if __name__ == "__main__":
    unittest.main()
