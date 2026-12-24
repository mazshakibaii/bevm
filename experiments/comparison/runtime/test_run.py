"""Contract tests for run.py. Set BENCH_DIR to a build.sh output to also check the real adapters."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import run

class Runner(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

        self.fakes = {}
        patch = mock.patch.object(run.kit, "sample", lambda exe, packet: self.fakes[exe](packet))
        patch.start()
        self.addCleanup(patch.stop)

    def canned(self, name, ns=lambda n: 60_000_000, **change):
        path = self.temp / name
        path.write_text(name)
        want = {c["id"]: c["expected"] for c in run.CASES}
        turn = iter(range(10**6))

        def answer(x):
            row = dict(id=x["id"], iterations=x["iterations"], consistent=True, elapsedNs=ns(next(turn)), **want[x["id"]])
            return {**row, **change} if x["id"] == run.PRIMARY else row

        self.fakes[path] = answer
        return path

    def compare(self, a, b, pairs=30):
        counts = {c["id"]: 1000 for c in run.CASES}
        return run.compare(a, b, counts, pairs, self.temp / "out")

    def test_the_loop_expectation_is_worked_out_by_hand(self):
        case = run.CASES[-1]
        # n(n+1)(2n+1)/6 at n = 1000. 48 gas a turn plus 20 outside the loop.
        self.assertEqual(int(case["expected"]["output"], 16), 333_833_500)
        self.assertEqual(case["gas"] - case["expected"]["gasLeft"], 48_020)

    def test_clean_control_then_ratio(self):
        got = self.compare(self.canned("a", ns=lambda n: 90_000_000), self.canned("b"))
        self.assertEqual(got["status"], "screen-only")
        self.assertEqual(got["ab"]["sum-squares"]["pairedMedianRatio"], 1.5)

    def test_noisy_control_stops_before_any_ratio(self):
        noisy = lambda n: 60_000_000 + 9_000_000 * (n * n % 7 % 3)
        got = self.compare(self.canned("a"), self.canned("b", ns=noisy))
        self.assertEqual(got["status"], "inconclusive")
        self.assertNotIn("ab", got)
        self.assertFalse((self.temp / "out/ab.jsonl").exists())

    def test_short_batch_is_inconclusive(self):
        got = self.compare(self.canned("a"), self.canned("b", ns=lambda n: 49_999_999))
        self.assertEqual(got["status"], "inconclusive")
        self.assertNotIn("ab", got)

    def test_unequal_work_aborts(self):
        for i, change in enumerate(({"gasLeft": 1981}, {"status": "revert"}, {"output": "0x"}, {"iterations": 999},
                       {"consistent": False})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                run.compare(self.canned("a", **change), self.canned("b"), {c["id"]: 1000 for c in run.CASES}, 30,
                            self.temp / f"bad{i}")

    def test_identical_binaries_cannot_be_compared(self):
        exe = self.canned("a")
        with self.assertRaises(ValueError):
            self.compare(exe, exe)


@unittest.skipUnless("BENCH_DIR" in os.environ, "set BENCH_DIR")
class Adapters(unittest.TestCase):
    build = Path(os.environ.get("BENCH_DIR", "."))

    def test_both_engines_do_the_expected_work(self):
        for name in ("bevm-bench", "revm-bench"):
            for case in run.CASES:
                with self.subTest(engine=name, case=case["id"]):
                    run.ask(self.build / name, case, 100)

    def test_one_gas_short_is_an_exception_in_both(self):
        case = dict(run.CASES[-1], gas=48_019, expected={"status": "exception", "gasLeft": 0, "output": "0x"})
        for name in ("bevm-bench", "revm-bench"):
            run.ask(self.build / name, case, 100)

    def test_the_wrong_engine_is_refused(self):
        with self.assertRaisesRegex(ValueError, "exact-42 mismatch in status"):
            run.ask(self.build / "bevm-wrong", run.CASES[0], 100)


if __name__ == "__main__":
    unittest.main()
