"""Tests for run.py, geth.py and generate.py. The programs and the clock are fakes, so nothing is timed here."""
import contextlib
import importlib.util
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import tomllib
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Under its plain name, because geth.py imports it.
run = sys.modules["run"] = load("run", HERE / "run.py")
geth, generate = load("fast_geth", HERE / "geth.py"), load("fast_generate", HERE / "generate.py")
# Two transfers worked out by hand, and the same replies in other spellings.
old = load("workloads_test", HERE.parent / "workloads/test_run.py")

NAMES = ("bevm", "old", "fast")
SIX = ["eth", "transfer", "swap", "block", "crowd", "spread"]


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.now, self.log = 10**9, []  # every batch as (program, workload, N)
        self.ns = {"bevm": lambda case, turn: 2_000_000, "old": lambda case, turn: 4_000_000, "fast": lambda case, turn: 1_000_000}
        self.edit = {name: lambda rows: rows for name in NAMES}
        self.timing = lambda name, row: row
        (self.temp / "cases").mkdir()
        pins = {}
        for case in SIX:
            text = "".join(json.dumps(r) + "\n" for r in old.inputs(case)).encode()
            (self.temp / "cases" / f"{case}.jsonl").write_bytes(text)
            pins[case] = {"input": hashlib.sha256(text).hexdigest(), **run.found(case, old.replies(case))}
        self.pins = self.temp / "geth.json"
        self.pins.write_text(json.dumps(pins))
        for name in NAMES:
            (self.temp / name).write_text(name)

        def fake(argv, input, capture_output, timeout):
            name, case, n = Path(argv[0]).name, json.loads(input.splitlines()[0])["id"][:-2], int(argv[1])
            self.log.append((name, case, n))
            ns = self.ns[name](case, len(self.log)) * n
            self.now += ns + 1
            rows = self.edit[name]((old.respelled if name == "fast" else list)(old.replies(case)))
            last = self.timing(name, {"elapsedNs": ns, "iterations": n, "gasUsed": 42_000})
            return SimpleNamespace(returncode=0, stdout="".join(json.dumps(r) + "\n" for r in [*rows, last]).encode(), stderr=b"")

        for target, name, new in ((run, "PINS", self.pins), (run.subprocess, "run", fake), (run.shared.time, "monotonic_ns", lambda: self.now),
                                  (run.shared, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}), (run, "commit", lambda: {"commit": None}),
                                  (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *options, out="out"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main([*options, *(str(self.temp / x) for x in (*NAMES, "cases", out))])
        self.said = said.getvalue()
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_a_clean_run_has_eighteen_results(self):
        code, got = self.go()
        self.assertEqual((code, got["status"], got["primary"]), (0, "valid", "block in fast"))
        self.assertEqual(list(got["comparisons"]), ["fast", "old", "builds"])
        # 2 ms against 1 ms, 2 ms against 4 ms, 4 ms against 1 ms.
        for label, ratio in (("fast", 2.0), ("old", 0.5), ("builds", 4.0)):
            one = got["comparisons"][label]
            self.assertEqual((one["status"], len(one["runs"]), list(one["runs"][0]["comparison"])), ("valid", 1, SIX))
            for row in one["runs"][0]["comparison"].values():
                self.assertEqual((row["ratio"], row["ci95"], len(row["pairs"])), (ratio, [ratio, ratio], 36))
        self.assertEqual(set(got["hashes"]), {*NAMES, "run.py", "workloads/run.py", "RULE.md", "geth.json", *(f"{c}.jsonl" for c in SIX)})

    def test_each_comparison_times_its_own_two_programs_in_turn(self):
        self.go()
        big = [x for x in self.log if x[2] >= 50]
        # 36 pairs of six workloads, after a control of the second program alone.
        self.assertEqual(len(big), 3 * 2 * 432)
        for i, (a, b) in enumerate((("bevm", "fast"), ("bevm", "old"), ("old", "fast"))):
            control, pairs = big[i * 864:i * 864 + 432], big[i * 864 + 432:(i + 1) * 864]
            self.assertEqual({name for name, _, _ in control}, {b})
            for case in SIX:
                self.assertEqual([name for name, c, _ in pairs if c == case], [a, b, b, a] * 18)

    def test_the_log_names_the_programs_of_each_comparison(self):
        self.go()
        pilots = [line for line in self.said.splitlines() if " pilot block " in line]
        for line, names in zip(pilots, (("BEVM", "fast REVM"), ("BEVM", "old REVM"), ("old REVM", "fast REVM")), strict=True):
            self.assertRegex(line, f"us {names[0]} and .* us {names[1]}$")

    def test_a_dry_run_asks_for_one_pass_and_shows_no_time(self):
        self.ns = dict.fromkeys(NAMES, lambda case, turn: 7_654_321)  # would stand out
        self.assertEqual(self.go("--check-only"), (0, None))
        self.assertEqual(sorted(self.log), sorted((name, case, 1) for name in NAMES for case in SIX))
        for shown in ("7654", "7.65", "elapsed", " ms", " us"):
            self.assertNotIn(shown, self.said)

    def test_a_failed_control_is_repeated_once_and_the_next_comparison_still_runs(self):
        self.ns["old"] = lambda case, turn: 1_000_000 * (4 + turn * 7 % 5)
        code, got = self.go()
        self.assertEqual((code, got["status"]), (1, "inconclusive"))
        self.assertEqual({k: (v["status"], len(v["runs"])) for k, v in got["comparisons"].items()},
                         {"fast": ("valid", 1), "old": ("inconclusive", 2), "builds": ("valid", 1)})
        self.assertFalse(any("comparison" in one for one in got["comparisons"]["old"]["runs"]))

    def test_a_short_batch_among_the_pairs_is_not_repeated(self):
        timed = lambda: sum(n >= 50 for _, _, n in self.log)
        self.ns["bevm"] = lambda case, turn: 400_000 if 432 < timed() <= 864 else 2_000_000
        _, got = self.go()
        self.assertEqual((got["status"], got["comparisons"]["fast"]["status"], len(got["comparisons"]["fast"]["runs"])), ("inconclusive", "inconclusive", 1))

    def test_other_work_in_a_later_batch_ends_the_run(self):
        late = lambda: len(self.log) > 700
        for change in ({"gasUsed": 42_001}, {"iterations": 1}, {"elapsedNs": 0}, {"elapsedNs": 10**12}, {"extra": 1}):
            with self.subTest(change=change):
                self.log.clear()
                self.timing = lambda name, row: {**row, **change} if late() else row
                code, got = self.go(out="-".join(map(str, change.items())))
                self.assertEqual((code, got["status"], list(got["comparisons"])), (1, "invalid", ["fast"]))
        self.timing = lambda name, row: row
        self.log.clear()
        self.edit["fast"] = lambda rows: [dict(r, output="0x01") for r in rows] if late() else rows
        code, got = self.go(out="output")
        self.assertEqual((code, got["status"]), (1, "invalid"))
        self.assertIn("output", got["comparisons"]["fast"]["error"])

    def test_any_difference_from_geth_is_refused_before_anything_is_timed(self):
        account = lambda rows: rows[1]["post"][old.TO]
        faults = {
            "gas": lambda rows: rows[0].update(gasUsed=20_999), "status": lambda rows: rows[0].update(success=False),
            "output": lambda rows: rows[0].update(output="0x01"), "log order": lambda rows: rows[0]["logs"].reverse(),
            "log": lambda rows: rows[0]["logs"].pop(), "topic": lambda rows: rows[0]["logs"][0].update(topics=[]),
            "balance": lambda rows: account(rows).update(balance="0x6"), "nonce": lambda rows: account(rows).update(nonce="0x2"),
            "code": lambda rows: account(rows).update(code="0x01"), "slot": lambda rows: account(rows).update(storage={}),
            "zero slot": lambda rows: account(rows)["storage"].update({"0x9": "0x0"}), "account": lambda rows: rows[1]["post"].pop(old.FEES),
            "id": lambda rows: rows[0].update(id="other"), "missing": lambda rows: rows.pop(), "order": lambda rows: rows.reverse(),
        }
        for name in NAMES:
            for fault, spoil in faults.items():
                with self.subTest(program=name, fault=fault):
                    self.log.clear()
                    self.edit = {n: lambda rows: rows for n in NAMES}
                    self.edit[name] = lambda rows: (spoil(rows), rows)[1] if rows[0]["id"].startswith("spread") else rows
                    self.assertEqual(self.go(), (1, None))
                    self.assertIn("refused", self.said)
                    self.assertEqual({n for _, _, n in self.log}, {1})

    def test_all_three_agreeing_on_a_wrong_result_is_refused(self):
        self.edit = {n: lambda rows: [dict(r, output="0x01") for r in rows] for n in NAMES}
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("differs from Geth", self.said)

    def test_only_pinned_inputs_and_different_programs_are_taken(self):
        path = self.temp / "cases/crowd.jsonl"
        text = path.read_text()
        path.write_text(text + "\n".join(text.splitlines()[1:]).replace("crowd-1", "crowd-2"))
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("crowd.jsonl is not the pinned input", self.said)
        path.write_text(text)
        (self.temp / "old").write_text("fast")
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("same binary", self.said)

    def test_a_changed_program_ends_the_run(self):
        def ns(case, turn):
            if turn > 18:  # after the comparison with Geth
                (self.temp / "bevm").write_text("another")
            return 2_000_000
        self.ns["bevm"] = ns
        code, got = self.go()
        self.assertEqual((code, got["status"], list(got["comparisons"])), (1, "invalid", ["fast"]))

    def test_a_busy_machine_is_not_a_run(self):
        with mock.patch.object(run.shared, "quiet", side_effect=run.shared.Busy("Machine is not quiet")):
            code, got = self.go()
        self.assertEqual((code, got["status"], list(got["comparisons"])), (1, "not-started", ["fast"]))

    def test_old_results_are_never_overwritten(self):
        self.go()
        before = (self.temp / "out/result.json").read_bytes()
        self.assertEqual(self.go()[0], 1)
        self.assertEqual((self.temp / "out/result.json").read_bytes(), before)


class Fast(unittest.TestCase):
    def test_the_patch_only_adds_lines_and_none_to_the_timed_function(self):
        lines = (HERE / "revm/main.patch").read_text().splitlines()[2:]
        self.assertFalse([x for x in lines if x.startswith("-")])
        source = (HERE.parent / "workloads/revm/src/main.rs").read_text().splitlines()
        start = next(i for i, x in enumerate(source, 1) if x.startswith("fn timed("))
        end = source.index("}", start) + 1
        for hunk in (x for x in lines if x.startswith("@@")):
            at, count = map(int, hunk.split()[1][1:].split(","))
            self.assertTrue(at + count <= start or at > end, hunk)

    def test_the_patch_forgets_hashes_before_every_timed_pass(self):
        self.assertIn("\n+    let others = forget::others(&sequence)?;\n     let mut elapsed = Duration::ZERO;\n     for i in 0..iterations {\n+        forget::forget(&others);\n         let (time, evm) = timed(&sequence, &want)?;\n",
                      (HERE / "revm/main.patch").read_text())

    def test_it_is_built_like_the_program_for_whole_blocks(self):
        here, blocks = HERE / "revm", HERE.parent / "blocks/revm"
        fast, whole = (tomllib.loads((x / "Cargo.toml").read_text()) for x in (here, blocks))
        self.assertEqual(fast["profile"], whole["profile"])
        whole["dependencies"]["alloy-primitives"]["features"].remove("serde")  # only a whole block needs it
        for name in ("revm", "alloy-primitives", "tikv-jemallocator"):
            self.assertEqual(fast["dependencies"][name], whole["dependencies"][name])
        flags = [re.search("RUSTFLAGS='(.+)'", (x / "build.sh").read_text())[1] for x in (here, blocks)]
        self.assertEqual(flags[0], flags[1])


class Inputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)
        generate.main(cls.folder)
        cls.rows = {name: geth.load(cls.folder, name) for name in SIX}

    def test_they_are_the_pinned_ones(self):
        pins = json.loads((HERE / "geth.json").read_text())
        for name in SIX:
            self.assertEqual(run.digest(self.folder / f"{name}.jsonl"), pins[name]["input"])

    def test_the_first_four_are_those_of_the_published_figures(self):
        published = json.loads((HERE.parents[1] / "evidence/benchmarks-v0.2.0/revm.json").read_text())["hashes"]
        for name in SIX[:4]:
            self.assertEqual(run.digest(self.folder / f"{name}.jsonl"), published[f"{name}.jsonl"])

    def test_the_new_ones_have_the_steps_of_block_and_people_who_come_once(self):
        kinds = lambda name: [(geth.kind(r), r["tx"]["gasLimit"], r["tx"]["value"]) for r in self.rows[name]]
        for name in ("crowd", "spread"):
            rows = self.rows[name]
            self.assertEqual(kinds(name), kinds("block"))
            self.assertEqual({r["tx"]["nonce"] for r in rows}, {"0x"})
            people = [p for r in rows for p in {r["tx"]["sender"], self.receiver(r)}]
            self.assertEqual(len(people), len(set(people)))
            self.assertEqual(len(people), 256 + 192)  # a swap pays its sender
        contracts = lambda name: [{r["tx"]["to"] for r in self.rows[name][n:n + 4] if r["tx"]["data"] != "0x"} for n in range(0, 256, 4)]
        self.assertEqual(len(set.union(*contracts("crowd"))), 3)
        self.assertEqual(sum(map(len, contracts("spread"))), len(set.union(*contracts("spread"))))
        self.assertEqual(len(set.union(*contracts("spread"))), 192)

    @staticmethod
    def receiver(row):
        data = row["tx"]["data"]
        return row["tx"]["to"] if data == "0x" else "0x" + (data[10:74] if "transfer" in row["id"] else data[202:266])[24:]

    def test_the_gas_comes_from_that_of_block(self):
        for name in ("crowd", "spread"):
            gas = geth.expected_gas(self.rows[name], self.rows["block"])
            self.assertEqual(sum(gas), json.loads((HERE / "geth.json").read_text())[name]["gasUsed"])
        self.assertEqual(geth.expected_gas(self.rows["block"], self.rows["block"]), geth.GAS["block"])


if __name__ == "__main__":
    unittest.main()
