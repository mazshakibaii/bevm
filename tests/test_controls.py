"""S04 seams: classify(), rows(), render(), the runner's refusals and the committed evidence. Offline, no compiler needed.
Expected slots are literals worked by hand from the scenario in cases.json."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/controls"
EVIDENCE = ROOT / "evidence/S04"
sys.path.insert(0, str(EXPERIMENT))
import controls

EXPECTED = {"D1": 5, "D2": 42, "D3": 5, "R1": 42, "C1": 1700000000, "C2": 1700000000, "C3": 1700000000,
            "W1": 10, "W2": 10}
EXPLORATORY = {"X1": 1700000000, "X2": 1700000000, "X3": 42}


# The nine preregistered cases and start state, as committed at 660133c before any program existed.
PREREGISTERED = "4d93efad7944c4a2588480cff95b3c77936ff70fbb4b80916c2ba7389fcacd28"
RUNS = {"evidence/S04": set(EXPECTED) | {"X1", "X2"}, "evidence/S04/nested": {"X3"}}
SPEC = json.loads((EXPERIMENT / "cases.json").read_text())

# Copied from cargo 1.97.1 with the target absent. The second is what a std dependency prints in that state.
NO_TARGET = """error[E0463]: can't find crate for `core`
  = note: the `x86_64-unknown-none` target may not be installed
"""
NO_TARGET_STD = NO_TARGET + NO_TARGET.replace("`core`", "`std`")
NO_STD = """error[E0463]: can't find crate for `std`
  = note: the `x86_64-unknown-none` target may not support the standard library
"""
MOVED = "error[E0382]: use of moved value: `child`"


def stage(code, text=""):
    return {"exit": code, "log": text}


def built(run, lint=stage(0)):
    return {"compile": stage(0), "compile_bare": stage(0), "lint": lint, "run": run}


def refused(code=101, text=MOVED):
    return {name: stage(code, text) for name in ("compile", "compile_bare", "lint")}


class Classify(unittest.TestCase):
    def classify(self, stages, expected=5, cause="E0382", **more):
        return controls.classify(stages, expected, cause, "rust", **more)

    def check(self, stages, want, **more):
        got = self.classify(stages, **more)
        self.assertEqual((got["first_detection"], got["safe"]), want)

    def inconclusive(self, stages, **more):
        with self.assertRaises(controls.Inconclusive):
            self.classify(stages, **more)

    def test_compiler_rejection_needs_the_declared_cause(self):
        self.check(refused(), ("compiler", "yes"))
        self.inconclusive(refused(text="error: linker `cc` not found"))

    def test_missing_target_is_not_a_clock_detection(self):
        for case in ("C1", "C2", "C3"):
            cause = controls.cause(SPEC, case, "rust_raii")
            for log in (NO_TARGET, NO_TARGET_STD, NO_TARGET_STD + NO_STD):
                stages = built(stage(0, "slot=9\n")) | {"compile_bare": stage(101, log)}
                self.inconclusive(stages, cause=cause)
        stages = built(stage(0, "slot=9\n")) | {"compile_bare": stage(101, NO_STD)}
        self.check(stages, ("compiler", "no"), cause=controls.cause(SPEC, "C2", "rust_raii"))

    def test_unrelated_name_error_is_not_a_clock_detection(self):
        log = "error[E0433]: cannot find module or crate `serde` in this scope"
        self.inconclusive(refused(text=log), cause=controls.cause(SPEC, "C1", "rust_raii"))

    def test_crashed_compiler_is_inconclusive_even_with_the_cause(self):
        for code in (-11, 127, 1, None, True):
            self.inconclusive(refused(code))

    def test_only_a_recognised_trap_counts_as_runtime(self):
        trap = stage(101, "thread 'main' panicked at frame/src/lib.rs:7:5:\nx\n")
        self.check(built(trap), ("runtime", "not_observed"))
        self.assertEqual(controls.verdict("mutant", self.classify(built(trap))), "stopped_at_runtime")
        for code in (-11, 127, 1, 101, None):
            self.inconclusive(built(stage(code)))
        self.inconclusive(built(stage(-11, trap["log"])))

    def test_malformed_output_is_inconclusive(self):
        for text in ("", "slot=5", "slot=-5\n", "slot=5\nslot=5\n", "noise\nslot=5\n"):
            self.inconclusive(built(stage(0, text)))

    def test_missing_or_impossible_stages_are_inconclusive(self):
        whole = built(stage(0, "slot=5\n"))
        for name in whole:
            self.inconclusive({k: v for k, v in whole.items() if k != name})
        self.inconclusive(refused() | {"run": stage(0, "slot=5\n")})
        self.inconclusive({"compile": refused()["compile"]})
        self.inconclusive({})

    def test_lint_rejection_still_reports_the_unsafe_run(self):
        self.check(built(stage(0, "slot=99\n"), stage(101, MOVED)), ("lint", "no"))

    def test_automatic_rollback_is_safe_and_undetected(self):
        got = self.classify(built(stage(0, "slot=5\n")))
        self.assertEqual((got["first_detection"], got["safe"]), ("none", "yes"))
        self.assertEqual(controls.verdict("mutant", got), "prevented_by_automatic_rollback")

    def test_lost_write_is_not_reported_as_correct(self):
        self.check(built(stage(0, "slot=5\n")), ("differential", "rolled_back"), expected=42, rolled_back=5)

    def test_wrong_state_is_found_by_the_oracle_only(self):
        self.check(built(stage(0, "slot=99\n")), ("differential", "no"))


class Runner(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

    def run_tool(self, *args, **env):
        return subprocess.run([sys.executable, "-B", str(EXPERIMENT / "controls.py"), *map(str, args)],
                              env={**os.environ, **env}, text=True, capture_output=True)

    def test_replay_never_writes_into_existing_evidence(self):
        kept = self.temp / "kept"
        kept.write_text("x")
        for where in (self.temp, EVIDENCE):
            before = {p: p.read_bytes() for p in where.rglob("*") if p.is_file()}
            done = self.run_tool("run", where, "D1")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("new or empty directory", done.stderr)
            self.assertEqual({p: p.read_bytes() for p in where.rglob("*") if p.is_file()}, before)

    def test_replay_needs_an_output_directory(self):
        self.assertIn("Usage", self.run_tool("run").stderr)
        self.assertIn("Usage", self.run_tool("run", "D1").stderr)

    def test_preflight_refuses_an_absent_bare_target(self):
        fake = self.temp / "rustc"
        fake.write_text(f"#!/bin/sh\necho {self.temp}/absent\n")
        fake.chmod(0o755)
        with self.assertRaises(controls.Inconclusive):
            controls.require_target(str(fake))

    def test_incomplete_table_is_refused(self):
        results = json.loads((EVIDENCE / "results.json").read_text())["results"]
        for broken in (results[1:], results + results[:1], []):
            with self.assertRaises(controls.Inconclusive):
                controls.rows(SPEC, broken, "evidence/S04")


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results, cls.rows = {}, {}
        for where in RUNS:
            cls.results[where] = json.loads((ROOT / where / "results.json").read_text())["results"]
            with (ROOT / where / "controls.csv").open(newline="") as f:
                cls.rows[where] = list(csv.DictReader(f))

    def test_preregistered_cases_are_unchanged(self):
        frozen = [c for c in SPEC["cases"] if not c.get("post_freeze")]
        text = json.dumps([SPEC["start"], frozen], sort_keys=True)
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), PREREGISTERED)
        self.assertEqual({c["id"]: c["expected"] for c in frozen}, EXPECTED)

    def test_later_cases_are_labelled(self):
        late = {c["id"]: c["expected"] for c in SPEC["cases"] if c.get("post_freeze")}
        self.assertEqual(late, EXPLORATORY)

    def test_header_matches_the_frozen_template(self):
        template = (ROOT / "parity/evidence/controls.csv").read_text().splitlines()[0]
        for where in RUNS:
            self.assertEqual((ROOT / where / "controls.csv").read_text().splitlines()[0], template)

    def test_every_case_has_a_mutant_and_a_twin(self):
        for where, ids in RUNS.items():
            want = {(c["id"], i, k) for c in SPEC["cases"] if c["id"] in ids
                    for i in c["implementations"] for k in ("valid", "mutant")}
            got = [(r["case_id"], r["implementation"], r["mutation_or_valid"]) for r in self.rows[where]]
            self.assertEqual(len(got), len(set(got)))
            self.assertEqual(set(got), want)

    def test_every_valid_twin_builds_lints_and_matches(self):
        for r in sum(self.results.values(), []):
            if r["variant"] == "valid":
                self.assertEqual({s["exit"] for s in r["stages"].values()}, {0}, r["case"])
                self.assertEqual(r["stages"]["run"]["log"], f"slot={(EXPECTED | EXPLORATORY)[r['case']]}\n")

    def test_csv_follows_from_the_recorded_stages(self):
        for where in RUNS:
            self.assertEqual(controls.rows(SPEC, self.results[where], where), self.rows[where])

    def test_diagnostics_support_each_rejection(self):
        for row in sum(self.rows.values(), []):
            log = (ROOT / row["diagnostic_path"]).read_text()
            if row["first_detection"] in ("compiler", "lint"):
                self.assertRegex(log, controls.cause(SPEC, row["case_id"], row["implementation"]))
                self.assertEqual(row["mutation_or_valid"], "mutant")

    def test_each_program_differs_only_at_marked_lines(self):
        for c in SPEC["cases"]:
            for i in c["implementations"]:
                text = controls.source(c["id"], i).read_text()
                valid, mutant = controls.render(text, "valid"), controls.render(text, "mutant")
                self.assertNotEqual(valid, mutant)
                self.assertNotIn("//@", valid + mutant)


if __name__ == "__main__":
    unittest.main()
