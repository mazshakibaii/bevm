"""Issue 142 checks: what a night of generated transactions tells people, and the workflow that runs it.

`gh` is a program that writes down what it was given. Nothing here reaches GitHub.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "adapters/fuzz/report.py"
WORKFLOW = (ROOT / ".github/workflows/generated.yml").read_text()
GH = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
folder = Path(__file__).parent
if "--input" not in sys.argv:
    print((folder / "seen").read_text(), end="")
elif (folder / "broken").exists():
    sys.exit(1)
else:
    sent = json.load(sys.stdin)
    with (folder / "sent").open("a") as out:
        out.write(json.dumps({"path": sys.argv[2], **sent}) + "\\n")
    print(json.dumps({"number": 900}))
"""
# What an engine could say to break out of a title, a table, a code block or a shell.
EVIL = "gasUsed` | $(touch pwned) ``` @someone #1 <img> ${{ github.token }}"


def outcomes(**counts):
    return {name: {"total": n, "why: x" if name == "known" else "why": n} for name, n in counts.items()}


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.folder = self.temp / "night"
        self.folder.mkdir()

    def night(self, *differences, case="0x00", private=False, ours=True):
        fork = {"fork": "Osaka", "generated": 1500, "outcomes": outcomes(agrees=1400, known=7, unsupported=93), "geth": outcomes(agrees=1500)}
        new = []
        for n, difference in enumerate(differences):
            new.append({"engines": ["revm", "geth"], "difference": difference, "ours": ours, "transactions": 4, "forks": ["Berlin", "Osaka"], "first": "s:1",
                        "file": f"{n}.json"})
            (self.folder / f"{n}.json").write_text(json.dumps({"case": {}, "input": {"id": "s:1", "code": case}, "bevm": {"reason": difference},
                                                               "eelsAgreesWith": ["revm", "geth"], "ours": ours}))
        if private:
            (self.folder / "look-privately.json").write_text(json.dumps({"commit": "c0ffee", "seed": "s"}))
        (self.folder / "Osaka.json").write_text(json.dumps(fork))
        (self.folder / "night.json").write_text(json.dumps({"commit": "c0ffee", "seed": "s", "forks": {"Osaka": fork}, "new": new}))

    def report(self, what, code=0):
        path = self.temp / "gh"
        path.write_text(GH)
        path.chmod(0o755)
        env = {**os.environ, "PATH": f"{self.temp}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b", "GITHUB_SERVER_URL": "https://example.invalid",
               "GITHUB_RUN_ID": "77"}
        done = subprocess.run([sys.executable, "-B", REPORT, what, self.folder], text=True, capture_output=True, env=env, cwd=self.temp)
        self.assertEqual(done.returncode, code, done.stderr)
        return done.stdout


class Summary(Folder):
    def test_a_clean_night_shows_its_range_and_what_it_could_not_compare(self):
        self.night(private=True)
        self.assertNotIn("No new difference", self.report("summary"))
        self.assertIn("needs a private look", self.report("summary"))
        (self.folder / "look-privately.json").unlink()
        text = self.report("summary")
        self.assertIn("## No new difference", text)
        self.assertIn("Commit `c0ffee`, seed `s`", text)
        self.assertIn("| Osaka | 0 to 1,499 | REVM | 1,400 | 0 | 0 | 7 | 93 | 0 |", text)
        self.assertIn("| REVM | `why` | 93 |", text)

    def test_a_failed_night_is_neither_clean_nor_different(self):
        self.night("gasUsed")
        (self.folder / "night.json").unlink()
        text = self.report("summary")
        self.assertIn("## The run failed", text)
        self.assertNotIn("ifference |", text)
        # What it did before it failed still counts as run.
        self.assertIn("| Osaka | 0 to 1,499 |", text)
        (self.folder / "look-privately.json").write_text("{}")
        self.assertIn("needs a private look", self.report("summary"))

    def test_a_night_that_hid_something_shows_its_range_alone(self):
        self.night(private=True)
        brief = {"commit": "c0ffee", "seed": "s", "fork": "Osaka", "generated": 1500}
        (self.folder / "Osaka.json").write_text(json.dumps(brief))
        (self.folder / "night.json").write_text(json.dumps({"commit": "c0ffee", "seed": "s", "forks": {"Osaka": brief}, "new": []}))
        text = self.report("summary")
        self.assertTrue(text.endswith("| Fork | Cases |\n|---|---:|\n| Osaka | 0 to 1,499 |\n"), text)
        (self.folder / "night.json").unlink()
        self.assertTrue(self.report("summary").endswith("| Osaka | 0 to 1,499 |\n"))

    def test_a_night_that_never_started_has_failed(self):
        self.folder.rmdir()
        self.assertIn("## The run failed", self.report("summary"))

    def test_text_from_an_engine_stays_text(self):
        self.night(EVIL)
        text = self.report("summary")
        self.assertIn("## New differences: 1", text)
        row = next(line for line in text.splitlines() if "touch" in line)
        # Six cells, and code spans that close.
        self.assertEqual((row.count("|"), row.count("`")), (7, 8))


class Issues(Folder):
    def issues(self, *seen, code=0):
        (self.temp / "seen").write_text("".join(json.dumps(x) + "\n" for x in seen))
        return self.report("issues", code)

    def sent(self):
        path = self.temp / "sent"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def test_a_new_difference_opens_an_issue_with_its_case(self):
        self.night("gasUsed")
        self.assertIn("Opened issue 900 for gasUsed", self.issues())
        (issue,) = self.sent()
        self.assertEqual((issue["path"], issue["labels"]), ("repos/a/b/issues", ["needs-triage"]))
        self.assertEqual(issue["title"], "BEVM differs from the specification on generated transactions: gasUsed")
        self.assertIn("https://example.invalid/a/b/actions/runs/77", issue["body"])
        # The block replays as it is.
        case = json.loads(re.search(r"```json\n(.*)\n```", issue["body"])[1])
        self.assertEqual(case["input"], {"id": "s:1", "code": "0x00"})

    def test_a_cause_with_an_open_issue_gets_no_second_one(self):
        self.night("gasUsed")
        self.issues()
        body = self.sent()[0]["body"]
        self.assertIn("`revm`, `geth`", body)
        self.assertIn("Issue 5 already has gasUsed", self.issues({"number": 5, "state": "open", "body": body}))
        self.assertEqual(len(self.sent()), 1)
        # Other words are another cause. An issue may have no text.
        self.night("gasUsed", "logs")
        self.issues({"number": 5, "state": "open", "body": body}, {"number": 6, "state": "open", "body": None})
        self.assertEqual([x["title"].split(": ")[1] for x in self.sent()[1:]], ["logs"])

    def test_a_cause_that_comes_back_gets_a_new_issue_that_names_the_closed_one(self):
        self.night("gasUsed", private=True)
        self.issues()
        closed = [{"number": n, "state": "closed", "body": x["body"]} for n, x in enumerate(self.sent(), 7)]
        self.issues(*closed)
        self.assertEqual([re.findall(r"#\d+", x["body"]) for x in self.sent()], [[], [], ["#7"], ["#8"]])
        # The new one is open, so it holds back a third.
        self.issues({"number": 9, "state": "open", "body": self.sent()[2]["body"]}, {"number": 10, "state": "open", "body": self.sent()[3]["body"]}, *closed)
        self.assertEqual(len(self.sent()), 4)

    def test_a_hidden_difference_opens_one_issue_that_says_how_to_repeat_the_night(self):
        self.night(private=True)
        self.issues()
        (issue,) = self.sent()
        self.assertIn("https://example.invalid/a/b/actions/runs/77", issue["body"])
        for words in ("git checkout c0ffee", "gh run download 77 --name s ", " --again "):
            self.assertIn(words, issue["body"])
        # What it may have found is in none of this, not even which engine or fork it was.
        self.assertNotRegex(issue["title"] + issue["body"].split("```")[0] + self.report("summary").split("\n| Fork")[0], "(?i)geth|revm|osaka|gasUsed")
        self.assertIn("Issue 5 already asks for a private look", self.issues({"number": 5, "state": "open", "body": issue["body"]}))
        self.assertEqual(len(self.sent()), 1)

    def test_a_folder_with_every_difference_opens_no_issue(self):
        self.night("gasUsed", ours=False)
        self.issues(code=1)
        self.assertEqual(self.sent(), [])

    def test_only_issues_of_the_workflow_count(self):
        # The filter runs inside gh, so look at it here.
        self.assertIn('select(.user.login == "github-actions[bot]")', REPORT.read_text())

    def test_one_night_opens_five_issues_at_most(self):
        self.night(*(f"kind {chr(65 + n)}" for n in range(7)))
        self.assertEqual(self.issues().count("No issue for"), 2)
        self.assertEqual(len(self.sent()), 5)

    def test_text_from_an_engine_stays_text(self):
        self.night(EVIL, case="```\n@someone")
        self.issues()
        (issue,) = self.sent()
        self.assertNotRegex(issue["title"], "[@#`]")
        outside = re.sub(r"```json\n.*?\n```", "", issue["body"], flags=re.S)
        self.assertEqual(issue["body"].count("```"), 2)
        self.assertNotIn("@", re.sub(r"`[^`]*`", "", outside))
        self.assertFalse((self.temp / "pwned").exists())

    def test_a_long_case_stays_in_the_artifact(self):
        self.night("gasUsed", case="0x" + "00" * 40_000)
        self.issues()
        (issue,) = self.sent()
        self.assertLess(len(issue["body"]), 3000)
        self.assertIn("It is `0.json` in the run's artifact", issue["body"])

    def test_a_refusal_by_github_fails_the_step(self):
        self.night("gasUsed")
        (self.temp / "broken").touch()
        self.issues(code=1)


class Workflow(unittest.TestCase):
    def setUp(self):
        compare, self.difference = WORKFLOW.split("\n  difference:\n")
        self.head, self.compare = compare.split("\n  compare:\n")

    def test_it_runs_at_night_and_by_hand_on_main_alone(self):
        self.assertRegex(self.head, r"\n  schedule:\n    - cron: '[1-9]\d? \d+ \* \* \*'\n  workflow_dispatch:\n\n")
        self.assertNotRegex(self.head, r"pull_request|push:")
        self.assertTrue(self.compare.startswith("    if: github.ref == 'refs/heads/main'\n"))
        # The other job needs the first one's word, which a skipped job does not give.
        self.assertIn("    needs: compare\n    if: ${{ !cancelled() && needs.compare.outputs.new == 'true' }}\n", self.difference)

    def test_two_runs_never_overlap_and_share_no_group_with_the_other_checks(self):
        self.assertIn("\n  group: bevm-generated-transactions\n  cancel-in-progress: false\n", self.head)
        self.assertNotIn("bevm-generated", (ROOT / ".github/workflows/boat.yml").read_text())

    def test_only_the_last_job_may_write_and_only_to_issues(self):
        self.assertIn("\npermissions:\n  contents: read\n\n", self.head)
        self.assertEqual(re.findall(r"\w+: write", WORKFLOW), ["issues: write"])
        self.assertIn("    permissions:\n      contents: read\n      issues: write\n", self.difference)
        # One step sees the token, and it runs only report.py.
        self.assertEqual(re.findall(r"github\.token|secrets\.", WORKFLOW), ["github.token"])
        self.assertRegex(self.difference, r'GH_TOKEN: \$\{\{ github\.token \}\}\n        run: python3 -B adapters/fuzz/report\.py issues "\$RUNNER_TEMP/night"\n')
        self.assertEqual(WORKFLOW.count("persist-credentials: false"), WORKFLOW.count("actions/checkout@"))

    def test_every_action_is_pinned_and_no_script_holds_an_expression(self):
        self.assertTrue(all(re.search(r"@[0-9a-f]{40}$", line) for line in re.findall(r"uses: (.*)", WORKFLOW)))
        for script in re.findall(r"(?m)^ +run: (.*(?:\n {10}.*)*)", WORKFLOW):
            self.assertNotIn("${{", script)

    def test_the_seed_names_the_run_and_its_attempt(self):
        self.assertIn('--seed "night-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT" ', self.compare)
        # The artifact has the same name, which the issue relies on. And only `--again` shows what must stay private.
        self.assertIn("          name: night-${{ github.run_id }}-${{ github.run_attempt }}\n", self.compare)
        self.assertNotIn("--again", WORKFLOW)

    def test_it_reads_the_test_data_that_boat_keeps(self):
        boat = (ROOT / ".github/workflows/boat.yml").read_text()
        for pattern in (r"  DATA: \|\n(?:    .*\n)+", r"key: >-\n(?: {12}.*\n)+", r"actions/cache/restore@\S+", r"path: \$\{\{ format\(env\.DATA.*"):
            self.assertEqual(re.search(pattern, WORKFLOW)[0], re.search(pattern, boat)[0])

    def compare_step(self, code, night):
        """Run the step itself with a run.sh that ends with `code`."""
        script = textwrap.dedent(self.compare.split("        id: compare\n        run: |\n")[1].split("      - name:")[0])
        with tempfile.TemporaryDirectory() as temp:
            for name, text in (("bevm-env/env", ""), ("adapters/fuzz/run.sh", f"mkdir -p {temp}/night\n" + (f"touch {temp}/night/night.json\n" if night else "") + f"exit {code}")):
                (Path(temp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(temp) / name).write_text(text)
            out = Path(temp) / "output"
            out.touch()
            done = subprocess.run(["bash", "-e", "-c", script], cwd=temp, text=True, capture_output=True,
                                  env={**os.environ, "RUNNER_TEMP": temp, "GITHUB_OUTPUT": str(out), "GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1"})
            return done.returncode, out.read_text()

    def test_a_difference_a_failure_and_a_clean_night_look_different(self):
        self.assertEqual(self.compare_step(0, True), (0, ""))
        # The first job stays green, and the second one is red.
        self.assertEqual(self.compare_step(1, True), (0, "new=true\n"))
        self.assertTrue(self.difference.rstrip().endswith("run: exit 1"))
        # A crash of Python or a build that failed also ends with 1.
        for code, night in ((1, False), (2, False), (2, True), (143, False)):
            self.assertEqual(self.compare_step(code, night), (2, ""))


if __name__ == "__main__":
    unittest.main()
