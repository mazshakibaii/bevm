"""Contract tests for run.py. The engines, the checker and the clock are fakes, so no engine is timed here."""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run

SENDER, TO, FEES = ("0x" + d * 20 for d in ("33", "44", "55"))
ENV = {"currentCoinbase": FEES, "currentGasLimit": "0x01c9c380", "currentNumber": "0x01", "currentTimestamp": "0x03e8",
       "currentRandom": "0x00", "currentDifficulty": "0x00", "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"}


def inputs(name):
    """Two plain transfers of 5 wei. The sender starts with 1,000,000 wei."""
    pre = {SENDER: {"nonce": "0x00", "balance": "0x0f4240", "code": "0x", "storage": {}},
           TO: {"nonce": "0x01", "balance": "0x00", "code": "0x00", "storage": {"0x01": "0x2a"}}}
    return [{"id": f"{name}-{i}", "fork": "Osaka", "env": ENV, "pre": {} if i else pre,
             "tx": {"type": 0, "sender": SENDER, "nonce": "0x01" if i else "0x", "gasLimit": "0x5208", "to": TO,
                    "value": "0x05", "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09",
                    "accessList": []}} for i in range(2)]


def replies(name):
    """Worked out by hand: each transfer costs 21000 * 9 + 5 = 189005 wei and pays 21000 * 2 = 42000 to the block."""
    rows = []
    for i, (left, got, paid) in enumerate(((810_995, 5, 42_000), (621_990, 10, 84_000))):
        rows.append({"id": f"{name}-{i}", "status": "accepted", "output": "0x", "gasUsed": 21_000, "success": True,
                     "logs": [{"address": TO, "topics": ["0x" + "01" * 32], "data": "0x02"},
                              {"address": TO, "topics": [], "data": "0x"}],
                     "post": {SENDER: {"nonce": hex(i + 1), "balance": hex(left), "code": "0x", "storage": {}},
                              TO: {"nonce": "0x1", "balance": hex(got), "code": "0x00", "storage": {"0x1": "0x2a"}},
                              FEES: {"nonce": "0x0", "balance": hex(paid), "code": "0x", "storage": {}}}})
    return rows


def respelled(rows):
    """The same replies with padded quantities, upper-case digits and accounts in another order."""
    pad = lambda q: "0x" + q[2:].zfill(64).upper()
    out = copy.deepcopy(rows)
    for r in out:
        r["post"] = {k: {"storage": {pad(s): pad(v) for s, v in a["storage"].items()}, "code": a["code"],
                         "balance": pad(a["balance"]), "nonce": pad(a["nonce"])}
                     for k, a in reversed(r["post"].items())}
    return out


CHECKER = '''import json, sys
rows = [json.loads(x) for x in sys.stdin]
sys.exit(0 if len(rows) == 2 and all(r["gasUsed"] == 21000 and r["success"] for r in rows) else "wrong")
'''
ENGINE = '''#!{python}
import json, sys, time

name = json.loads(sys.stdin.read().splitlines()[0])["id"][:-2]
print({rows!r}.replace("NAME", name))
print(json.dumps({{"elapsedNs": 1000, "iterations": int(sys.argv[1]), "gasUsed": 42000}}))
'''


class Case(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.cases = self.temp / "cases"
        self.cases.mkdir()
        for name in run.CASES:
            self.write(name, inputs(name))
        # The layout of the repository, with a fake checker, so that no test needs the real one.
        self.tool = self.temp / "tool"
        (self.tool / "fixtures").mkdir(parents=True)
        for f in ("run.py", "RULE.md"):
            shutil.copy(HERE / f, self.tool)
        (self.tool / "fixtures/check.py").write_text(CHECKER)

    def write(self, name, rows):
        (self.cases / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


class Driver(Case):
    """main() in this process, with the process boundary and the clock replaced."""

    def setUp(self):
        super().setUp()
        self.now = 10**9
        self.log = []         # every engine batch as (side, workload, N)
        self.limits = {}      # the largest time limit per side
        self.ns = {"A": lambda case, n, turn: 2_000_000 * n, "B": lambda case, n, turn: 1_000_000 * n}
        self.edit = {"A": lambda rows, turn: rows, "B": lambda rows, turn: respelled(rows)}
        self.timing = lambda side, row: row
        self.extra_wall = lambda side, n: 0
        for side in "AB":
            (self.temp / side).write_text(side)
        real = subprocess.run
        checker = self.tool / "fixtures/check.py"

        def fake(argv, **kw):
            side = {str(self.temp / s): s for s in "AB"}.get(str(argv[0]))
            if side is None:
                return real(argv, **kw)
            name, n = json.loads(kw["input"].splitlines()[0])["id"][:-2], int(argv[1])
            turn = len(self.log)
            self.log.append((side, name, n))
            self.limits[side] = max(self.limits.get(side, 0), kw["timeout"])
            ns = self.ns[side](name, n, turn)
            wall = ns + self.extra_wall(side, n)
            if wall > kw["timeout"] * 1e9:
                raise subprocess.TimeoutExpired(argv, kw["timeout"])
            self.now += wall
            rows = self.edit[side](replies(name), turn)
            last = self.timing(side, {"elapsedNs": ns, "iterations": n, "gasUsed": 42_000})
            text = "".join(json.dumps(r) + "\n" for r in rows + [last])
            return SimpleNamespace(returncode=0, stdout=text.encode(), stderr=b"")

        for target, name, new in ((run.subprocess, "run", fake), (run.time, "monotonic_ns", lambda: self.now),
                                  (run, "CHECKER", checker), (run, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}),
                                  (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *options, out="out"):
        self.said = io.StringIO()
        with contextlib.redirect_stdout(self.said):
            code = run.main([*options, *(str(self.temp / x) for x in ("A", "B", "cases", out))])
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def timed(self):
        """The batches after preflight, which asks each engine once per workload."""
        return self.log[8:]

    def test_a_clean_run_reports_every_workload(self):
        code, got = self.go()
        self.assertEqual((code, got["status"], got["primary"], len(got["runs"])), (0, "valid", "block", 1))
        only = got["runs"][0]
        for name in ("eth", "transfer", "swap", "block"):
            self.assertEqual(only["iterations"][name], 105)
            self.assertEqual(len(only["control"][name]["pairs"]), 36)
            row = only["comparison"][name]
            self.assertEqual(row["pairs"], [[210_000_000, 105_000_000]] * 36)
            self.assertEqual((row["ratio"], row["ci95"], row["medianNs"]), (2.0, [2.0, 2.0], [210_000_000, 105_000_000]))
            # 42,000 gas in 2 ms and in 1 ms.
            self.assertEqual(row["gasPerSecond"], [21_000_000, 42_000_000])
            self.assertEqual(got["gas"][name], [21_000, 21_000])
        self.assertEqual(got["machine"]["core"], "cpu3")
        self.assertEqual(set(got["hashes"]), {"bevm", "revm", "run.py", "RULE.md", "check.py", *(f"{c}.jsonl" for c in run.CASES)})

    def test_control_comes_first_and_order_alternates(self):
        self.go()
        pairs = self.timed()[-576:]
        control, both = pairs[:288], pairs[288:]
        self.assertEqual({side for side, _, _ in control}, {"B"})
        for name in run.CASES:
            sides = "".join(s for s, c, _ in both if c == name)
            self.assertEqual(sides, "ABBA" * 18)

    def test_the_result_stays_small_and_progress_has_times(self):
        self.go()
        self.assertLess((self.temp / "out/result.json").stat().st_size, 20_000)
        self.assertEqual([p.name for p in (self.temp / "out").iterdir()], ["result.json"])
        said = self.said.getvalue().splitlines()
        self.assertLess(len(said), 80)
        for line in said:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ ")
        for name in run.CASES:
            for stage in ("preflight", "pilot", "control", "comparison"):
                self.assertTrue([x for x in said if f" {stage} " in x and f" {name} " in x], (name, stage))

    def test_a_failed_control_is_repeated_once_and_never_shows_a_ratio(self):
        self.ns["B"] = lambda case, n, turn: 250_000 * n * (4 + (case == "swap") * (turn * 7 % 5))
        code, got = self.go()
        self.assertEqual((code, got["status"], len(got["runs"])), (1, "inconclusive", 2))
        for one in got["runs"]:
            self.assertEqual(len(one["control"]["swap"]["pairs"]), 36)
            self.assertNotIn("comparison", one)

    def test_a_repeat_can_pass_and_the_failed_run_is_kept(self):
        self.ns["B"] = lambda case, n, turn: 250_000 * n * (4 + (turn < 200) * (turn * 7 % 5))
        code, got = self.go()
        self.assertEqual((code, got["status"], len(got["runs"])), (0, "valid", 2))
        self.assertNotIn("comparison", got["runs"][0])
        self.assertIn("comparison", got["runs"][1])

    def test_a_short_control_batch_fails_the_control(self):
        self.ns["B"] = lambda case, n, turn: 49_999_999 if n > 100 and turn == 100 else 1_000_000 * n
        _, got = self.go()
        self.assertEqual(len(got["runs"]), 2)

    def test_nothing_is_repeated_once_the_comparison_began(self):
        late = lambda n, turn: turn > 400 and n > 100
        self.ns["A"] = lambda case, n, turn: 49_999_999 if late(n, turn) else 2_000_000 * n
        code, got = self.go()
        self.assertEqual((code, got["status"], len(got["runs"])), (1, "inconclusive", 1))
        self.assertEqual(len(got["runs"][0]["comparison"]["block"]["pairs"]), 36)

    def test_a_large_speed_gap_needs_few_pilots_and_no_timeout(self):
        # BEVM 5,000 times slower, and each engine spends four times its timed work outside the timer.
        self.ns = {"A": lambda case, n, turn: 5_000_000 * n, "B": lambda case, n, turn: 1_000 * n + 2_000}
        self.extra_wall = lambda side, n: n * {"A": 20_000_000, "B": 4_000}[side]
        code, got = self.go()
        self.assertEqual((code, got["status"]), (0, "valid"))
        pilots = got["runs"][0]["pilots"]["block"]
        self.assertLessEqual(len(pilots["A"]), 2)
        self.assertLessEqual(len(pilots["B"]), 4)
        self.assertLess(max(n for n, _ in pilots["A"]), 10)
        self.assertGreater(self.limits["A"], 2_600)

    def test_a_hung_batch_ends_the_run_and_keeps_the_pairs(self):
        self.ns["A"] = lambda case, n, turn: 10**15 if turn > 400 else 2_000_000 * n
        code, got = self.go()
        self.assertEqual((code, got["status"], len(got["runs"])), (1, "invalid", 1))
        self.assertIn("timed out", got["error"])
        self.assertIn(None, got["runs"][0]["comparison"]["eth"]["pairs"][-1] + got["runs"][0]["comparison"]["block"]["pairs"][-1])

    def test_unequal_work_in_a_later_batch_ends_the_run(self):
        def change(field, value):
            def edit(rows, turn):
                if turn >= 350:
                    rows[1][field] = value
                return rows
            return edit
        for field, value in (("gasUsed", 21_001), ("success", False), ("output", "0x01"), ("logs", []), ("post", {})):
            with self.subTest(field=field):
                self.log.clear()
                self.edit["B"] = change(field, value)
                code, got = self.go(out=f"out-{field}")
                self.assertEqual((code, got["status"], len(got["runs"])), (1, "invalid", 1))
                self.assertIn(field, got["error"])

    def test_preflight_refuses_any_difference(self):
        def log_order(rows): rows[0]["logs"].reverse()
        def balance(rows): rows[0]["post"][TO]["balance"] = "0x6"
        def slot(rows): rows[1]["post"][TO]["storage"] = {}
        def zero_slot(rows): rows[1]["post"][TO]["storage"]["0x9"] = "0x0"
        def code_(rows): rows[0]["post"][TO]["code"] = "0x01"
        def gas(rows): rows[0]["gasUsed"] = 20_999
        def bool_gas(rows): rows[0]["gasUsed"] = True
        def name(rows): rows[0]["id"] = "other"
        def missing(rows): rows.pop()
        def field(rows): del rows[0]["logs"]
        for spoil in (log_order, balance, slot, zero_slot, code_, gas, bool_gas, name, missing, field):
            with self.subTest(spoil=spoil.__name__):
                self.edit["A"] = lambda rows, turn: (spoil(rows), rows)[1]
                code, got = self.go("--check-only")
                self.assertEqual((code, got), (1, None))

    def test_both_engines_agreeing_on_the_wrong_gas_is_refused_by_the_checker(self):
        for side in "AB":
            self.edit[side] = lambda rows, turn: [dict(r, gasUsed=21_001) for r in rows]
        self.timing = lambda side, row: dict(row, gasUsed=42_002)
        code, _ = self.go("--check-only")
        self.assertEqual(code, 1)
        self.assertIn("checker", self.said.getvalue())

    def test_a_checker_that_accepts_anything_is_refused(self):
        run.CHECKER.write_text("import sys; sys.stdin.read()")
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("one gas", self.said.getvalue())

    def test_bad_timing_lines_are_refused(self):
        for change in ({"iterations": 2}, {"gasUsed": 41_999}, {"elapsedNs": 0}, {"elapsedNs": 1.5}, {"elapsedNs": True},
                       {"extra": 1}, {"elapsedNs": 10**12}):  # the last is longer than the process lived
            with self.subTest(change=change):
                self.timing = lambda side, row: {**row, **change}
                self.assertEqual(self.go("--check-only")[0], 1)

    def test_inputs_outside_the_shared_spec_are_refused(self):
        def kind(r): r[1]["tx"]["type"] = 2
        def create(r): r[1]["tx"]["to"] = "0x"
        def fee(r): r[1]["tx"]["maxFeePerGas"] = "0x0a"
        def env(r): r[1]["env"] = dict(ENV, currentNumber="0x02")
        def pre(r): r[1]["pre"] = r[0]["pre"]
        def twin(r): r[1]["id"] = r[0]["id"]
        for spoil in (kind, create, fee, env, pre, twin):
            with self.subTest(spoil=spoil.__name__):
                rows = inputs("swap")
                spoil(rows)
                self.write("swap", rows)
                self.assertEqual(self.go("--check-only")[0], 1)
                self.assertEqual(self.log, [])

    def test_check_only_times_nothing(self):
        code, got = self.go("--check-only")
        self.assertEqual((code, got), (0, None))
        self.assertEqual([n for _, _, n in self.log], [1] * 8)

    def test_a_busy_machine_is_not_a_run(self):
        with mock.patch.object(run, "quiet", side_effect=run.Busy("Machine is not quiet")):
            code, got = self.go()
        self.assertEqual((code, got["status"], got["runs"]), (1, "not-started", []))
        self.assertEqual(self.timed(), [])

    def test_old_results_are_never_overwritten(self):
        self.go()
        before = (self.temp / "out/result.json").read_bytes()
        self.assertEqual(self.go()[0], 1)
        self.assertEqual((self.temp / "out/result.json").read_bytes(), before)

    def test_the_interval_matches_the_frozen_kit(self):
        spec = importlib.util.spec_from_file_location("kit_bench", HERE.parents[1] / "parity/tools/bench.py")
        kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
        ratios = [0.9 + (i * 17 % 36) / 100 for i in range(36)]
        self.assertEqual(run.interval(ratios), kit.interval(ratios))


class CommandLine(Case):
    """The documented command with real processes."""

    def setUp(self):
        super().setUp()
        for name, change in (("bevm", lambda r: r), ("revm", respelled)):
            text = "\n".join(json.dumps(r) for r in change(replies("NAME")))
            exe = self.temp / name
            exe.write_text(ENGINE.format(python=sys.executable, rows=text))
            exe.chmod(0o755)

    def call(self, *args, **kw):
        return subprocess.run([sys.executable, "-B", str(self.tool / "run.py"), *map(str, args)], text=True, capture_output=True, **kw)

    def test_check_only(self):
        got = self.call("--check-only", self.temp / "bevm", self.temp / "revm", self.cases)
        self.assertEqual((got.returncode, got.stderr), (0, ""), got.stdout)
        self.assertIn("ready", got.stdout)

    def test_timing_needs_one_cpu(self):
        if len(os.sched_getaffinity(0)) == 1:
            self.skipTest("only one CPU here")
        got = self.call(self.temp / "bevm", self.temp / "revm", self.cases, self.temp / "out")
        self.assertEqual(got.returncode, 1)
        self.assertIn("taskset", got.stdout)
        self.assertFalse((self.temp / "out").exists())

    def test_timing_needs_a_results_directory(self):
        self.assertEqual(self.call(self.temp / "bevm", self.temp / "revm", self.cases).returncode, 2)


if __name__ == "__main__":
    unittest.main()
