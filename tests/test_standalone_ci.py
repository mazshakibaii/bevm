"""What keeps the standalone checks honest: the counts CI accepts, the refusals, and the place of the steps in the workflow."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/release"))
import standalone_check as check

SCRIPT = ROOT / "tools/release/standalone.sh"
# The row of a case whose block hash is not in the fixture, and the summary of three cases with one of them.
UNKNOWN = {"status": "unsupported", "class": "unsupported", "actual": check.UNSUPPORTED["actual"], "expected": None}
WITH_UNKNOWN = {"status": {"pass": 2, "unsupported": 1}, "class": {"unsupported": 1},
                "expect": {"accepted": {"pass": 1, "unsupported": 1}, "invalid": {"pass": 1}}}


class Corpus(unittest.TestCase):
    """An invented corpus of three cases. The real one has its own pinned counts."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.manifest = [{"caseId": c, "key": "k" + c, "expect": e} for c, e in (("a", "accepted"), ("b", "accepted"), ("c", "invalid"))]
        self.rows = [{"caseId": r["caseId"], "key": r["key"], "status": "pass"} for r in self.manifest]

    def problems(self, rows=None, name="osaka", unsupported=None, **summary):
        def dump(name, values):
            (self.dir / name).write_text("".join(json.dumps(v) + "\n" for v in values))
            return hashlib.sha256((self.dir / name).read_bytes()).hexdigest()
        digests = {"manifest": dump("manifest.jsonl", self.manifest), "inputs": "1", "oracle": "2"}
        results = dump(f"{name}.jsonl", self.rows if rows is None else rows)
        whole = {"manifestCases": 3, "selected": 3, "status": {"pass": 3}, "class": {}, "faults": [], "unreproducedFaults": 0,
                 "expect": {"accepted": {"pass": 2}, "invalid": {"pass": 1}}, "sha256": {**digests, "results": results}}
        (self.dir / f"{name}.json").write_text(json.dumps({**whole, **summary}))
        pins = {"totals": {"variants": 3, "accepted": 2, "invalid": 1}, "sha256": {k + ".jsonl": v for k, v in digests.items()}}
        (self.dir / "pins.json").write_text(json.dumps(pins))
        return check.corpus(self.dir, name, self.dir / "manifest.jsonl", pins, unsupported)

    def test_a_whole_pass_is_accepted(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems(name="amsterdam"), [])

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

    def test_one_named_case_is_unsupported_and_no_other(self):
        self.manifest[1]["id"] = check.UNSUPPORTED["test"] + "[fork_Berlin-state_test]"
        a, b, c = self.rows
        unknown, whole = UNKNOWN, WITH_UNKNOWN
        self.assertEqual(self.problems([a, {**b, **unknown}, c], unsupported="b", **whole), [])
        for name, rows, summary in (
                ("it passes", [a, b, c], {}), ("it is missing", [a, c], whole), ("it fails", [a, {**b, **unknown, "status": "fail"}, c], whole),
                ("another reason", [a, {**b, **unknown, "actual": "fork Berlin"}, c], whole),
                ("another case", [{**a, **unknown}, b, c], whole),
                ("a second one", [{**a, **unknown}, {**b, **unknown}, c], {"status": {"pass": 1, "unsupported": 2}, "class": {"unsupported": 2},
                                                                         "expect": {"accepted": {"unsupported": 2}, "invalid": {"pass": 1}}}),
                ("a second one that the summary hides", [a, {**b, **unknown}, {**c, **unknown}], whole),
                ("a summary without it", [a, {**b, **unknown}, c], {})):
            with self.subTest(name):
                self.assertTrue(self.problems(rows, unsupported="b", **summary))
        with self.subTest("not named"):
            self.assertTrue(self.problems([a, {**b, **unknown}, c], **whole))
        with self.subTest("the case of another test"):
            self.manifest[1]["id"] = "tests/frontier/opcodes/test_other.py::test_other[fork_Berlin-state_test]"
            self.assertTrue(self.problems([a, {**b, **unknown}, c], unsupported="b", **whole))

    def test_the_runner_gets_the_list_and_the_verdict(self):
        """run.sh starts what the first call prints, and the second decides whether it goes on."""
        def call(*args):
            with mock.patch.object(sys, "argv", ["standalone_check.py", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                check.main()
            return out.getvalue().splitlines()
        self.assertEqual([line.split() for line in call()], [[fork, *paths] for fork, paths in check.CORPORA.items()])
        for fork, printed in (("osaka", "osaka: 3 of 3 pass"), ("berlin", "berlin: 2 of 3 pass, and b is unsupported, see unsupported.json")):
            if fork == "berlin":
                self.manifest[1]["id"] = check.UNSUPPORTED["test"] + "[fork_Berlin-state_test]"
                self.rows[1] |= UNKNOWN
            with self.subTest(fork), mock.patch.object(check, "CORPORA", {fork: (".", self.dir / "pins.json")}), \
                    mock.patch.dict(check.UNSUPPORTED, cases={"berlin": "b"}):
                self.assertEqual(self.problems(name=fork, unsupported={"berlin": "b"}.get(fork), **(WITH_UNKNOWN if fork == "berlin" else {})), [])
                self.assertEqual(call(str(self.dir), str(self.dir)), [printed])
                (self.dir / f"{fork}.jsonl").unlink()
                with self.assertRaisesRegex(SystemExit, f"^REFUSED {fork}: unreadable"):
                    call(str(self.dir), str(self.dir))

    def test_the_committed_totals_are_the_whole_corpus(self):
        totals = {fork: json.loads((ROOT / pins).read_text())["totals"] for fork, (_, pins) in check.CORPORA.items()}
        self.assertEqual({fork: (t["accepted"], t["invalid"]) for fork, t in totals.items()}, {
            "osaka": (13849, 815), "amsterdam": (15872, 1035), "prague": (13125, 794), "cancun": (10984, 594), "shanghai": (3785, 303),
            "paris": (3598, 291), "london": (3583, 291), "berlin": (3435, 158), "istanbul": (2637, 15), "constantinoplefix": (2510, 15),
            "byzantium": (2317, 15), "spuriousdragon": (946, 15), "tangerinewhistle": (870, 11), "homestead": (872, 11), "frontier": (806, 7)})

    def test_each_fork_up_to_cancun_has_one_unsupported_case(self):
        """REVM's adapter can't answer it either, and its reviewed score names the case."""
        found = {}
        for fork in set(check.CORPORA) - {"osaka", "amsterdam"}:
            missed = json.loads((ROOT / check.CORPORA[fork][1]).read_text())["revm"]["nonPasses"]
            found |= {fork: r["caseId"] for r in missed if r["actual"] == "hash of block 0 is not in the input"}
        self.assertEqual(len(found), 12)
        self.assertNotIn("prague", found)
        self.assertEqual(check.UNSUPPORTED["cases"], found)


class Prepared(unittest.TestCase):
    """prepare.sh always freezes every corpus that the checks score."""

    def test_the_older_forks_are_not_an_option(self):
        text = (ROOT / "tools/evm/prepare.sh").read_text()
        self.assertRegex(text, r"(?m)^for part in build osaka 'corpus corpus29 Osaka' 'corpus amsterdam Amsterdam' older; do ")
        with tempfile.TemporaryDirectory() as temp:
            done = subprocess.run(["bash", ROOT / "tools/evm/prepare.sh", temp + "/new", "--older"], capture_output=True, text=True)
            self.assertEqual((done.returncode, "Usage" in done.stderr, os.listdir(temp)), (2, True, []))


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


class Run(unittest.TestCase):
    """The whole script on a small invented checkout, up to the corpus check, which must refuse to pass without rows."""

    def run_with(self, **scripts):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root, prepared = Path(temp.name) / "checkout", Path(temp.name) / "prepared"
        files = {"build.sh": 'printf "#!/bin/sh\\n" > "$1"; chmod +x "$1"', "tests/run.sh": "echo ok 1 passed",
                 **{f"{n}/test.sh": "echo ok 1 passed" for n in ("consumer", "crypto", "curves", "direct", "pairing")}, **scripts}
        for name, text in files.items():
            if text is not None:
                (root / "standalone" / name).parent.mkdir(parents=True, exist_ok=True)
                (root / "standalone" / name).write_text(text + "\n")
        (root / "tools/release").mkdir(parents=True)
        for name in ("standalone.sh", "standalone_check.py", "clean-env.sh"):
            (root / "tools/release" / name).write_bytes((ROOT / "tools/release" / name).read_bytes())
        for name in ("standalone/tests/unsupported.json", *(pins for _, pins in check.CORPORA.values())):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((ROOT / name).read_bytes())
        prepared.mkdir()
        (prepared / "env").write_text("")
        git = ["git", "-C", root, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        out = Path(temp.name) / "out"
        done = subprocess.run(["bash", root / "tools/release/standalone.sh", out, "--prepared", prepared], capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("VERIFIED standalone", done.stdout)
        self.assertFalse((out / "summary.json").exists())
        return done.stderr

    def test_each_failure_stops_it_and_is_named(self):
        for name, script, why in (("build.sh", "exit 3", "build failed"), ("build.sh", ":", "made no program"),
                                  ("curves/test.sh", "echo ok 1 passed; exit 1", "test-curves failed"), *((f"{n}/test.sh", None, f"{n}/test.sh is missing") for n in ("consumer", "crypto", "curves", "direct", "pairing")),
                                  ("tests/run.sh", "exit 1", "test-signed-transactions failed"), ("tests/run.sh", "echo x >> \"$1\"", "program changed"),
                                  ("crypto/test.sh", "touch left-over", "checkout changed"), ("tests/run.sh", "echo ok 1 passed", "REFUSED")):
            with self.subTest(name=name, script=script):
                self.assertIn(why, self.run_with(**{name: script}))


class Workflow(unittest.TestCase):
    """The standalone steps belong to the native job, which the release gate requires."""

    def setUp(self):
        self.text = text = (ROOT / ".github/workflows/boat.yml").read_text()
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

    def test_the_results_of_every_corpus_are_kept(self):
        self.assertIn("            ${{ runner.temp }}/standalone/tests/*.*\n", self.jobs["native"])

    def test_the_host_keeps_its_security_settings(self):
        self.assertNotIn("sysctl", "".join(self.jobs.values()))

    def test_the_gate_needs_the_native_job(self):
        self.assertIn("needs: [verify, native]", self.jobs["gate"])

    def test_the_gate_passes_only_verified_commits(self):
        step = textwrap.dedent(self.jobs["gate"].split("        run: |\n")[1])
        for quick, native, needed, passes in (
                ("success", "success", "true", True), ("success", "skipped", "false", True),
                ("success", "skipped", "true", False), ("success", "skipped", "", False),
                ("success", "failure", "true", False), ("success", "cancelled", "true", False),
                ("failure", "success", "true", False), ("cancelled", "skipped", "false", False)):
            with self.subTest(quick=quick, native=native, needed=needed):
                done = subprocess.run(["bash", "-e", "-c", step], capture_output=True,
                                      env={**os.environ, "QUICK": quick, "NATIVE": native, "NEEDED": needed})
                self.assertEqual(done.returncode == 0, passes)

    def test_only_a_verified_push_to_main_can_publish(self):
        release = self.jobs["release"]
        self.assertIn("    needs: gate\n", release)
        self.assertIn("    if: github.ref == 'refs/heads/main' && github.event_name == 'push'\n", release)
        self.assertEqual([name for name, job in self.jobs.items() if "write" in job], ["release"])
        # What it compares, and the history to do so. test_ci.py runs the step itself.
        for line in ("fetch-depth: 0", "BEFORE: ${{ github.event.before }}", "GH_TOKEN: ${{ github.token }}"):
            self.assertIn(line, release)
        self.assertNotIn(" ref:", release)
        self.assertIn("\npermissions:\n  contents: read\n\n", self.text)
        for job in ("verify", "gate", "release"):
            self.assertNotIn("continue-on-error", self.jobs[job])
        self.assertIn("          else\n            echo native=true | tee", self.jobs["verify"])

    def test_a_later_merge_cannot_cancel_a_release(self):
        """GitHub keeps only the newest waiting run of a group, so each commit on main needs its own."""
        self.assertIn("\n  group: bevm-${{ github.workflow }}-${{ github.ref == 'refs/heads/main' && github.sha || github.ref }}\n", self.text)
        self.assertIn("\n  cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}\n", self.text)


if __name__ == "__main__":
    unittest.main()
