"""Tests for run.py. The programs are fakes, except in Starter, which runs small real ones. Nothing is timed for a result here."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("tail_run", HERE / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

WORKLOADS = ("mixed", "spread", "large", "reads")


def geth(name):
    return {"hash": f"0x{name}", "gasUsed": 21000, "stateRoot": "0x01", "receiptsRoot": "0x02", "receipts": ["0x03"], "requests": [], "post": {}, "refused": []}


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.log = []
        self.spoil = lambda key, value: value
        self.block = lambda name, turn, n: 2_000_000 if name == "bevm" else 1_000_000
        self.fixed = lambda name, turn, n: 3_000_000
        self.busy = 0.0
        (self.temp / "cases").mkdir()
        (self.temp / "tool/geth").mkdir(parents=True)
        for path in ("build/bevm/bevm-blocks", "build/revm/revm-blocks", "build/starter", "old/before", "old/after"):
            (self.temp / path).parent.mkdir(parents=True, exist_ok=True)
            (self.temp / path).write_text(path)
        for name in WORKLOADS:
            (self.temp / f"cases/{name}.json").write_text(json.dumps({"id": name}))
            (self.temp / f"cases/{name}.geth.json").write_text(json.dumps(geth(name)))
        for end in ("old", "refused"):
            (self.temp / f"cases/reads.{end}.json").write_text(json.dumps({"id": "reads"}))
        (self.temp / "tool/geth/SHA256SUMS").write_text("".join(
            f"{hashlib.sha256((self.temp / 'cases' / n).read_bytes()).hexdigest()}  {n}\n" for n in ("reads.json", "reads.geth.json", "reads.old.json", "reads.refused.json")))

        def process(starter, exe, args, path, long=False, limit=0):
            name, workload = Path(exe).name.removesuffix("-blocks"), Path(path).name.split(".")[0]
            mode = args[0] if args else "true" if name == "true" else Path(path).name.split(".")[1]
            self.log.append((name, workload, mode))
            out, wall = {}, 1
            if mode == "once":
                out = {"gasUsed": 21000, "hash": f"0x{workload}"}
            if mode == "whole":
                turn = sum(x == self.log[-1] for x in self.log)
                n = int(args[1])
                out = {"gasUsed": 21000, "hash": f"0x{workload}", "blockNs": [self.block(name, turn, i) for i in range(n)],
                       "fixedNs": [self.fixed(name, turn, i) for i in range(4 * n)]}
                wall = sum(out["blockNs"] + out["fixedNs"])
            if mode == "old":
                out = {"id": "reads", "blocks": [{"status": "accepted"}], "head": "0xreads", "post": {}}
            if mode == "refused":
                out = {"id": "reads", "blocks": [{"status": "invalid", "name": "INVALID_GAS_USED"}], "head": "0x00", "post": {}}
            text = json.dumps(self.spoil((name, workload, mode), out), separators=(",", ":"))
            peak = {"true": 1300, "before": 1171 * 1024, "after": (734 if long else 600) * 1024}.get(name, 100_000 + 1000 * (len(self.log) % 7))
            return text.encode(), self.spoil((name, workload, "peak"), peak), 0, wall

        def execute(exe, data, limit, *args):
            name, workload = Path(exe).name.removesuffix("-blocks"), json.loads(data)["id"]
            if (name, workload) == ("revm", "reads"):
                return self.spoil((name, workload, "check"), {"blocks": [{"status": "refused", "why": "INCORRECT_BLOCK_FORMAT"}]})
            return self.spoil((name, workload, "check"), {"blocks": [{"status": "accepted", **{k: geth(workload)[k] for k in run.blocks.VALUES}, "post": {}}]})

        for target, name, new in (
                (run, "process", process), (run, "HERE", self.temp / "tool"), (run.blocks, "execute", execute),
                (run, "middle", lambda draws: [min(draws), max(draws)]), (run, "RESAMPLES", 50),
                # The files and faults of the three older workloads are the business of ../blocks/test_run.py.
                (run.blocks, "preflight", lambda exes, folder, cases: None), (run.blocks, "commit", lambda: {"commit": None}),
                (run.shared, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}), (run.shared, "ticks", lambda: {"cpu3": (0, 0, 0)}),
                (run.shared, "load", lambda before, after, core: {"cpu": 1.0, "others": self.busy}), (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        for name in ("run.py", "RULE.md", "samples.patch", "starter.c"):
            (self.temp / "tool" / name).write_text(name)

    def go(self, *options, out="out"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main([*options, *(str(self.temp / x) for x in ("build", "old", "cases", out))])
        self.said = said.getvalue()
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_a_clean_run_keeps_every_sample_and_every_peak(self):
        code, got = self.go()
        self.assertEqual((code, got["status"]), (0, "valid"), self.said)
        rows = got["memory"]["rows"]
        # Two modes for two programs on three blocks and for BEVM on `reads`, and two blocks for the two old programs.
        self.assertEqual((len(rows), {len(r["peakKb"]) for r in rows}), (18, {7}))
        self.assertEqual({r["program"]: (r["minMb"], r["maxMb"], r["repeated"]) for r in rows if r["mode"] == "refused"},
                         {"before": (1171, 1171, True), "after": (600, 734, True)})
        self.assertEqual({w: list(x) for w, x in got["times"]["raw"].items()}, {w: ["bevm"] if w == "reads" else ["bevm", "revm"] for w in WORKLOADS})
        for programs in got["times"]["raw"].values():
            for runs in programs.values():
                self.assertEqual([(len(r["blockNs"]), len(r["fixedNs"])) for r in runs], [(200, 800)] * 10)
        self.assertEqual(got["times"]["workloads"]["mixed"]["ratio"]["p99"], [2.0, 2.0, 2.0])
        order = [name for name, w, mode in self.log if (w, mode) == ("mixed", "whole")][2:]
        self.assertEqual(order, ["bevm", "revm", "revm", "bevm"] * 5)
        self.assertEqual(set(got["hashes"]) >= {"bevm", "revm", "before", "after", "reads.json", "reads.old.json", "mixed.json"}, True)

    def test_memory_only_times_nothing_and_a_check_shows_no_figure(self):
        code, got = self.go("--memory-only")
        self.assertEqual((code, got["status"], "times" in got), (0, "valid", False))
        self.assertIn("memory alone", self.said)
        self.assertEqual(self.go("--check-only", out="none"), (0, None))
        for shown in (" MB", " ms", "ratio"):
            self.assertNotIn(shown, self.said)

    def test_wrong_work_is_refused_everywhere(self):
        change = lambda **fields: lambda v: {**v, **fields}
        first = lambda **fields: lambda v: {"blocks": [{**v["blocks"][0], **fields}]}
        plants = [
            (("bevm", "reads", "check"), first(gasUsed=21001)), (("bevm", "reads", "check"), first(stateRoot="0x00")),
            (("bevm", "reads", "check"), first(receipts=[])), (("bevm", "reads", "check"), first(post={"0x" + "11" * 20: {"nonce": "0x1", "balance": "0x0", "code": "0x", "storage": {}}})),
            (("bevm", "reads", "check"), first(status="refused")), (("revm", "reads", "check"), first(status="accepted")),
            (("bevm", "reads", "once"), change(gasUsed=1)), (("revm", "mixed", "once"), change(hash="0x00")), (("revm", "large", "load"), change(extra=1)),
            (("after", "reads", "old"), change(blocks=[{"status": "invalid"}])), (("before", "reads", "old"), change(head="0x00")),
            (("after", "reads", "refused"), change(blocks=[{"status": "accepted"}])),
            (("bevm", "spread", "whole"), change(gasUsed=1)), (("revm", "spread", "whole"), change(hash="0x00")), (("bevm", "mixed", "whole"), change(extra=1)),
            (("bevm", "mixed", "whole"), lambda v: {**v, "blockNs": v["blockNs"][1:]}), (("revm", "mixed", "whole"), lambda v: {**v, "fixedNs": v["fixedNs"][1:]}),
            (("bevm", "large", "whole"), lambda v: {**v, "blockNs": [0] + v["blockNs"][1:]}), (("bevm", "large", "whole"), lambda v: {**v, "blockNs": [1.5] + v["blockNs"][1:]}),
        ]
        for i, (key, plant) in enumerate(plants):
            with self.subTest(key=key, plant=i):
                self.spoil = lambda k, v: plant(v) if k == key else v
                self.assertEqual(self.go("--check-only", out="none"), (1, None))
                self.assertIn("refused", self.said)
                code, got = self.go(out=f"out{i}")
                self.assertEqual((code, got["status"]), (1, "invalid"))

    def test_wrong_work_late_in_the_run_makes_it_invalid(self):
        def late(key, value):
            return {**value, "gasUsed": 1} if key == ("revm", "large", "whole") and len(value["blockNs"]) > 1 and self.log.count(key) > 5 else value
        self.spoil = late
        code, got = self.go()
        self.assertEqual((code, got["status"]), (1, "invalid"))
        self.assertIn("another block ran", got["error"])

    def test_a_time_longer_than_its_process_is_refused(self):
        real = run.process
        with mock.patch.object(run, "process", lambda *a, **k: (*real(*a, **k)[:3], 10)):
            self.assertEqual(self.go()[1]["status"], "invalid")

    def test_a_high_starting_peak_makes_the_memory_invalid(self):
        self.spoil = lambda key, value: 3_000 if key[0] == "true" and key[2] == "peak" else value
        code, got = self.go("--memory-only")
        self.assertEqual((code, got["status"]), (1, "invalid"))
        self.assertIn("starter", got["error"])

    def test_each_control_can_fail(self):
        # Odd turns of REVM are its even processes, because the preflight has the first turn.
        self.block = lambda name, turn, n: 1_000_000 + 60_000 * (name == "revm" and turn % 2)
        self.assertEqual(self.go(out="a")[1]["times"]["failed"], [f"median of REVM against itself on {w}" for w in WORKLOADS[:3]])
        self.block = lambda name, turn, n: 1_000_000 + 120_000 * (name == "revm" and turn % 2 and n < 9)
        self.assertEqual(self.go(out="b")[1]["times"]["failed"], [f"p99 of REVM against itself on {w}" for w in WORKLOADS[:3]])
        self.block = lambda name, turn, n: 1_000_000
        self.fixed = lambda name, turn, n: 1_000_000 + 60_000 * (name == "bevm" and n % 50 == 0)
        self.assertEqual(self.go(out="c")[1]["times"]["failed"], [f"the fixed work of bevm on {w}" for w in WORKLOADS])
        # Its first round, whose memory is new, doesn't count. With it these would be more than 1%.
        self.fixed = lambda name, turn, n: 1_000_000 + 60_000 * (n < 4 or 100 < n < 107)
        self.assertEqual(self.go(out="d")[1]["status"], "valid")
        self.busy = 0.2
        code, got = self.go(out="e")
        self.assertEqual((code, got["status"], got["times"]["failed"]), (1, "inconclusive", ["other work on the machine"]))

    def test_slow_blocks_are_told_apart_by_their_place(self):
        # The 8th block is slow in every process, and one other in each process at a place of its own.
        self.block = lambda name, turn, n: 1_000_000 + n + 500_000 * (n == 7) + 400_000 * (n == 10 * turn)
        row = self.go()[1]["times"]["workloads"]["mixed"]["bevm"]
        self.assertEqual((row["slowest"], row["slowestOfTheProgram"], row["slowestPlace"]), (20, 10, 7))

    def test_a_ratio_compares_the_same_rounds_of_both_programs(self):
        # Each round has its own speed, and BEVM always takes twice as long. Only draws of other rounds could give another ratio.
        self.block = lambda name, turn, n: (1_000_000 + 100_000 * turn + n) * (2 if name == "bevm" else 1)
        for key, ratio in self.go()[1]["times"]["workloads"]["mixed"]["ratio"].items():
            self.assertEqual(ratio, [2, 2, 2], key)

    def test_another_input_or_a_changed_script_is_refused(self):
        path = self.temp / "cases/reads.json"
        path.write_text(path.read_text() + " ")
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("reads.json is not the pinned input", self.said)
        path.write_text(json.dumps({"id": "reads"}))
        self.spoil = lambda key, value: ((self.temp / "tool/RULE.md").write_text("another rule"), value)[1]
        self.assertIn("changed during the run", self.go()[1]["error"])


class Figures(unittest.TestCase):
    def test_a_percentile_is_the_value_at_its_place(self):
        rising = list(range(1, 2001))
        self.assertEqual([run.percentile(rising, p) for p in (50, 95, 99)], [1000, 1900, 1980])
        self.assertEqual(run.percentile([5], 99), 5)
        self.assertEqual(run.figures([[3, 1], [2, 4]]), {"median": 2, "p95": 4, "p99": 4, "max": 4})


class Intervals(unittest.TestCase):
    def test_whole_processes_are_resampled_and_two_programs_get_the_same_rounds(self):
        one, other = run.resampled([[1, 2], [3, 4]], run.SEED), run.resampled([[10, 20], [30, 40]], run.SEED)
        self.assertEqual(len(one), 5000)
        self.assertEqual({(d["median"], d["max"]) for d in one}, {(1, 2), (2, 4), (3, 4)})
        self.assertTrue([{k: 10 * v for k, v in d.items()} for d in one] == other, "the two programs drew other rounds")

    def test_an_interval_is_cut_at_places_125_and_4875(self):
        self.assertEqual(run.middle(range(4999, -1, -1)), [124, 4874])


class Starter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.exe = Path(temp.name) / "starter"
        subprocess.run([os.environ.get("BLOOD_CC", "clang-18"), "-O2", "-o", cls.exe, HERE / "starter.c"], check=True)

    def test_a_peak_is_that_of_the_program_alone(self):
        ballast = bytearray(b"\1" * (200 << 20))
        self.assertLess(run.process(self.exe, Path("/bin/true"), [], "/dev/null")[1], run.FLOOR_KB)
        out, peak, _, wall = run.process(self.exe, Path(sys.executable), ["-I", "-S", "-c", "x = bytearray(b'\\1' * (64 << 20)); print(input())"], __file__)
        self.assertEqual(out.decode().rstrip("\n"), Path(__file__).read_text().splitlines()[0])
        self.assertTrue(64 << 10 < peak < 180 << 10, peak)
        self.assertEqual(len(ballast), 200 << 20)

    def test_a_program_that_fails_or_hangs_is_refused(self):
        with self.assertRaisesRegex(ValueError, "failed. .*why"):
            run.process(self.exe, Path("/bin/sh"), ["-c", "echo why >&2; exit 3"], "/dev/null")
        with self.assertRaisesRegex(ValueError, "failed"):
            run.process(self.exe, Path("/bin/sleep"), ["30"], "/dev/null", limit=1)

    def test_a_long_name_is_over_64_letters(self):
        names = [run.process(self.exe, Path("/bin/sh"), ["-c", "echo $0"], "/dev/null", long)[0] for long in (False, True)]
        self.assertEqual(names, [b"./sh\n", b"./" * 32 + b"sh\n"])


if __name__ == "__main__":
    unittest.main()
