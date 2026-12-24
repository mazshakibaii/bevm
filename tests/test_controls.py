"""S04 seams: classify(), render() and the committed evidence. Offline, no compiler needed.
Expected slots are literals worked by hand from the scenario in cases.json."""
import csv
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/controls"
EVIDENCE = ROOT / "evidence/S04"
sys.path.insert(0, str(EXPERIMENT))
import controls

EXPECTED = {"D1": 5, "D2": 42, "D3": 5, "R1": 42, "C1": 1700000000, "C2": 1700000000, "C3": 1700000000,
            "W1": 10, "W2": 10}
EXPLORATORY = {"X1": 1700000000, "X2": 1700000000}


def stage(code, text=""):
    return {"exit": code, "log": text}


class Classify(unittest.TestCase):
    def check(self, stages, want, expected=5, cause="E0382"):
        got = controls.classify(stages, expected, cause)
        self.assertEqual((got["first_detection"], got["safe"]), want)

    def test_compiler_rejection_needs_the_declared_cause(self):
        self.check({"compile": stage(1, "error[E0382]: use of moved value")}, ("compiler", "yes"))
        with self.assertRaises(controls.Inconclusive):
            controls.classify({"compile": stage(1, "error: linker `cc` not found")}, 5, "E0382")

    def test_runtime_trap_is_never_a_compiler_rejection(self):
        stages = {"compile": stage(0), "lint": stage(0), "run": stage(101, "E0382 trap")}
        self.check(stages, ("runtime", "yes"))

    def test_lint_rejection_still_reports_the_unsafe_run(self):
        stages = {"compile": stage(0), "lint": stage(1, "E0382"), "run": stage(0, "slot=99\n")}
        self.check(stages, ("lint", "no"))

    def test_automatic_rollback_is_safe_and_undetected(self):
        stages = {"compile": stage(0), "lint": stage(0), "run": stage(0, "slot=5\n")}
        self.check(stages, ("none", "yes"))

    def test_lost_write_is_not_reported_as_correct(self):
        stages = {"compile": stage(0), "lint": stage(0), "run": stage(0, "slot=5\n")}
        got = controls.classify(stages, 42, "E0382", rolled_back=5)
        self.assertEqual((got["first_detection"], got["safe"]), ("differential", "rolled_back"))

    def test_wrong_state_is_found_by_the_oracle_only(self):
        stages = {"compile": stage(0), "lint": stage(0), "run": stage(0, "slot=99\n")}
        self.check(stages, ("differential", "no"))


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((EXPERIMENT / "cases.json").read_text())
        cls.results = json.loads((EVIDENCE / "results.json").read_text())["results"]
        with (EVIDENCE / "controls.csv").open(newline="") as f:
            cls.rows = list(csv.DictReader(f))

    def test_expected_slots_are_the_hand_worked_ones(self):
        frozen = {c["id"]: c["expected"] for c in self.spec["cases"] if not c.get("post_freeze")}
        self.assertEqual(frozen, EXPECTED)
        late = {c["id"]: c["expected"] for c in self.spec["cases"] if c.get("post_freeze")}
        self.assertEqual(late, EXPLORATORY)

    def test_header_matches_the_frozen_template(self):
        template = (ROOT / "parity/evidence/controls.csv").read_text().splitlines()[0]
        self.assertEqual((EVIDENCE / "controls.csv").read_text().splitlines()[0], template)

    def test_every_frozen_case_has_a_mutant_and_a_twin(self):
        want = {(c["id"], i, k) for c in self.spec["cases"] for i in c["implementations"] for k in ("valid", "mutant")}
        got = [(r["case_id"], r["implementation"], r["mutation_or_valid"]) for r in self.rows]
        self.assertEqual(len(got), len(set(got)))
        self.assertEqual(set(got), want)

    def test_every_valid_twin_builds_lints_and_matches(self):
        for r in self.results:
            if r["variant"] == "valid":
                self.assertEqual({s["exit"] for s in r["stages"].values()}, {0}, r["case"])
                self.assertEqual(r["stages"]["run"]["log"], f"slot={(EXPECTED | EXPLORATORY)[r['case']]}\n")

    def test_csv_follows_from_the_recorded_stages(self):
        self.assertEqual(controls.rows(self.spec, self.results), self.rows)

    def test_diagnostics_support_each_rejection(self):
        for row in self.rows:
            log = (ROOT / row["diagnostic_path"]).read_text()
            if row["first_detection"] in ("compiler", "lint"):
                cause = self.spec["causes"][row["implementation"]][row["case_id"][0]]
                self.assertRegex(log, re.compile(cause))
                self.assertEqual(row["mutation_or_valid"], "mutant")

    def test_each_program_differs_only_at_marked_lines(self):
        for c in self.spec["cases"]:
            for i in c["implementations"]:
                text = controls.source(c["id"], i).read_text()
                valid, mutant = controls.render(text, "valid"), controls.render(text, "mutant")
                self.assertNotEqual(valid, mutant)
                self.assertNotIn("//@", valid + mutant)


if __name__ == "__main__":
    unittest.main()
