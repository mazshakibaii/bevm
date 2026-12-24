#!/usr/bin/env python3
"""Checks on the judge: worked examples, a second model, and wrong programs that must fail."""
import pathlib, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
CHECK = HERE / "check.py"

# A stack of snapshots. check.py decides from the history instead, so the two share no method.
PROGRAM = r'''#!/usr/bin/env python3
import re, sys
task, bug = "%s", "%s"
start = [0] * 4 if task == "a" else [i == 0 for i in range(8)]
now, saved, out, gas = start[:], [], "", 0
for c in re.findall(r"W\d\d|[RA]\d|[BCDX]", sys.argv[1]):
    k = c[0]
    if k == "W": now[int(c[1])] = int(c[2])
    elif k == "R": out += str(now[int(c[1])])
    elif k == "A":
        i = int(c[1]); gas += 100 if now[i] else 2600
        if bug != "never-warm": now[i] = True
    elif k == "B": saved.append((now[:], gas))
    elif k == "C":
        old = saved.pop()
        if bug == "commit-discards": now = old[0]
        if bug == "commit-to-root" and saved: saved = [(now[:], g) for _, g in saved]
    elif k == "D":
        old = saved.pop()
        if bug != "rollback-ignored": now = old[0]
        if bug == "gas-rolls-back": gas = old[1]
    elif k == "X" and bug != "reset-ignored":
        now = start[:]
        if bug == "reset-all-cold": now = [False] * 8
        if bug == "reset-gas": gas = 0
        if bug == "reset-slot-0": now = [0] + [9] * 3
text = (out or ("" if bug == "no-dash" else "-")) if task == "a" else str(gas)
if bug == "constant": text = "970" if task == "a" else "5400"
if bug == "extra-line": text += "\nok"
if bug == "leading-zero": text = "0" + text
if bug == "silent": text = ""
if bug == "depth-3" and re.search("B[^CD]*B[^CD]*B[^CD]*B", sys.argv[1]): text = "0"
if bug == "short-input" and len(sys.argv[1]) > 150: text = "0"
print(text)
if bug == "hang": import time; time.sleep(60)
sys.exit(3 if bug == "exit-3" else 0)
'''
COMMON = ["commit-discards", "commit-to-root", "rollback-ignored", "reset-ignored", "constant",
          "extra-line", "leading-zero", "silent", "depth-3", "short-input", "hang", "exit-3"]
BUGS = {"a": COMMON + ["no-dash", "reset-slot-0"],
        "b": COMMON + ["never-warm", "gas-rolls-back", "reset-all-cold", "reset-gas"]}


class Judge(unittest.TestCase):
    def judge(self, task, bug, *args):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "program")
            path.write_text(PROGRAM % (task, bug))
            path.chmod(0o755)
            return self.run_check(task, str(path), *args)

    def run_check(self, *args):
        return subprocess.run([sys.executable, "-B", str(CHECK), *args], capture_output=True, text=True)

    def judge_all(self, jobs):
        with ThreadPoolExecutor(4) as pool:
            return list(zip(jobs, pool.map(lambda job: self.judge(*job), jobs)))

    def test_correct_programs_pass(self):
        for job, r in self.judge_all([(t, "", "--seed", s) for t in "ab" for s in ("45", "46")]):
            with self.subTest(job=job):
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertRegex(r.stdout, r"^PASS ")

    def test_wrong_programs_fail(self):
        for job, r in self.judge_all([(task, bug) for task, bugs in BUGS.items() for bug in bugs]):
            with self.subTest(job=job):
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertRegex(r.stdout, r"(?m)^FAIL ")

    def test_swapped_tasks_fail(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "program")
            path.write_text(PROGRAM % ("a", ""))
            path.chmod(0o755)
            self.assertEqual(self.run_check("b", str(path)).returncode, 1)

    def test_unusable_binary_is_an_error_not_a_verdict(self):
        for path in ("/nonexistent/program", "relative", str(CHECK.parent)):
            r = self.run_check("a", path)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertNotIn("PASS", r.stdout)


if __name__ == "__main__":
    unittest.main()
