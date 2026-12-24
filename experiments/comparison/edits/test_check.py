#!/usr/bin/env python3
"""Red controls for the maintenance evaluator: a correct model passes and each wrong rule fails."""
import pathlib, subprocess, sys, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor

CHECK = pathlib.Path(__file__).resolve().parent / "check.py"
# A stack of snapshots, unlike the evaluator's search through history.
PROGRAM = r'''#!/usr/bin/env python3
import re, sys
task, bug = "%s", "%s"
start = [0] * 4 if task == "a" else [i == 0 for i in range(8)]
now, saved, out, gas = start[:], [], "", 0
for c in re.findall(r"W\d\d|[RTAQ]\d|[BCDX]", sys.argv[1]):
    k, i = c[0], int(c[1]) if c[1:] else 0
    if k == "W": now[i] = int(c[2])
    elif k in "RT":
        if k == "R" or bug != "take-silent": out += str(now[i])
        if k == "T" and bug != "take-keeps": now[i] = 0
        if k == "T" and bug == "take-ignores-rollback":
            for old in saved: old[i] = 0
        if k == "T" and bug == "take-clears-all": now = [0] * 4
    elif k in "AQ":
        if k == "A" or bug != "query-free": gas += 100 if now[i] and (k == "A" or bug != "query-always-cold") else 2600
        if k == "A" or bug == "query-warms": now[i] = True
        if k == "Q" and bug == "query-cools": now[i] = i == 0
    elif k == "B": saved.append(now[:])
    elif k == "C": saved.pop()
    elif k == "D": now = saved.pop()
    elif k == "X": now = start[:]
print((out or "-") if task == "a" else gas)
'''
BUGS = {"a": ["take-keeps", "take-silent", "take-ignores-rollback", "take-clears-all"],
        "b": ["query-warms", "query-free", "query-always-cold", "query-cools"]}


def judge(job):
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d, "program")
        path.write_text(PROGRAM % job)
        path.chmod(0o755)
        return subprocess.run([sys.executable, "-B", str(CHECK), job[0], str(path)], capture_output=True, text=True)


class Edits(unittest.TestCase):
    def test_controls(self):
        jobs = [(task, bug) for task in "ab" for bug in [""] + BUGS[task]]
        with ThreadPoolExecutor(4) as pool:
            for job, r in zip(jobs, pool.map(judge, jobs)):
                with self.subTest(job=job):
                    self.assertEqual(r.returncode, int(bool(job[1])), r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
