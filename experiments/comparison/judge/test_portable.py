#!/usr/bin/env python3
"""The judge scripts use only the caller's environment. Needs the study tools on PATH."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, unittest

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = ("blood", "rustc", "cargo", "clang-18", "strip", "readelf", "taskset")


class Portable(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name, "a checkout")
        judge = self.root / "experiments/comparison/judge"
        judge.mkdir(parents=True)
        for name in ("judge.sh", "study.py", "check.py"):
            shutil.copy(HERE / name, judge)
        entry = judge.parent / "ab"
        entry.mkdir()
        # A real executable that answers wrongly, so a verdict proves the whole path ran.
        (entry / "build.sh").write_text('#!/bin/sh\ncp /bin/echo "$1"\n')
        (entry / "build.sh").chmod(0o755)
        self.judge = judge
        home = pathlib.Path(temp.name, "home")
        home.mkdir()
        rust = {"RUSTUP_HOME": os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
                "CARGO_HOME": os.environ.get("CARGO_HOME", os.path.expanduser("~/.cargo"))}
        self.env = {**os.environ, **rust, "HOME": str(home)}

    def run_in(self, *command, **env):
        return subprocess.run(command, cwd="/", env={**self.env, **env}, capture_output=True, text=True)

    def test_judge_needs_no_private_file(self):
        r = self.run_in("bash", str(self.judge / "judge.sh"), "ab")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("FAIL a ", r.stdout)

    @unittest.skipUnless(all(map(shutil.which, TOOLS)), "study tools not on PATH")
    def test_study_needs_no_private_file(self):
        git = ["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        for step in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run(git + step, check=True)
        out = self.root / "out.json"
        r = self.run_in(sys.executable, "-B", str(self.judge / "study.py"), str(out), "--samples", "1", "--entries", "ab")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        row = json.loads(out.read_text())["samples"][0]
        self.assertEqual((row["judge_exit"], row["stripped_judge_exit"]), (1, 1))

    def test_study_names_a_missing_tool(self):
        r = self.run_in(sys.executable, "-B", str(self.judge / "study.py"), "/nonexistent/out.json", PATH="/nonexistent")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("blood", r.stderr)


if __name__ == "__main__":
    unittest.main()
