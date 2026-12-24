#!/usr/bin/env python3
"""Run the Python tests so that a test which did not run cannot look like a pass. See docs/release.md.

Usage: strict.py --out REPORT.json [--tests DIR] [--policy FILE] [--jobs N]

Each test class gets its own process. Exit 0 and a report only if every test that discovery finds passed, apart from the
ones the policy names as optional, and every class the policy requires ran. Anything else exits 1 and leaves no report.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve()
SECONDS = 600  # For one class. The slowest real one needs about a minute.


class Outcomes(unittest.TestResult):
    """What happened to each test, by ID. A subtest or class failure counts against the test or class it belongs to."""

    def __init__(self):
        super().__init__()
        self.rows = {}

    def note(self, test, status, detail=""):
        name = test.id()
        if self.rows.get(name, ["pass"])[0] == "pass":  # A later pass never hides an earlier problem.
            self.rows[name] = [status, detail]

    def addSuccess(self, test): self.note(test, "pass")
    def addSkip(self, test, reason): self.note(test, "skipped", reason)
    def addFailure(self, test, err): self.note(test, "failed", self._exc_info_to_string(err, test))
    def addError(self, test, err): self.note(test, "failed", self._exc_info_to_string(err, test))
    def addExpectedFailure(self, test, err): self.note(test, "failed", "marked as an expected failure")
    def addUnexpectedSuccess(self, test): self.note(test, "failed", "marked as an expected failure, but passed")

    def addSubTest(self, test, subtest, err):
        if err:
            self.note(test, "failed", f"{subtest}\n{self._exc_info_to_string(err, test)}")


def flat(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flat(item)
        else:
            yield item


def discover(tests):
    """{class name: [test IDs]}. A module that cannot be imported becomes a class whose test fails."""
    found = {}
    for test in flat(unittest.defaultTestLoader.discover(str(tests))):
        found.setdefault(test.id().rpartition(".")[0], []).append(test.id())
    return found


def worker(tests, name, out):
    suite = unittest.TestSuite(t for t in flat(unittest.defaultTestLoader.discover(str(tests))) if t.id().rpartition(".")[0] == name)
    result = Outcomes()
    suite.run(result)
    Path(out).write_text(json.dumps(result.rows))


def run_class(tests, name):
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp) / "rows.json"
        try:
            done = subprocess.run([sys.executable, "-B", HERE, "--worker", name, "--tests", tests, "--out", out],
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SECONDS)
            text = done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            text = f"stopped after {SECONDS} s"
        return (json.loads(out.read_text()) if out.exists() else {}), text[-2000:]


def named(names, test):
    """The policy entry, a class or one test, that covers this test ID."""
    return next((n for n in names if test == n or test.startswith(n + ".")), None)


def judge(found, ran, policy):
    problems, passed, skipped = [], {}, {}
    required, optional = policy["required"], policy["optional"]
    tests = [t for ids in found.values() for t in ids]
    for name, ids in found.items():
        rows, text = ran[name]
        for test in ids:
            status, detail = rows.pop(test, ["did not run", text])
            if status == "pass":
                passed[name] = passed.get(name, 0) + 1
            elif status == "skipped" and named(optional, test):
                skipped[test] = optional[named(optional, test)]
            else:
                problems.append(f"{test}: {status}. {detail.strip()}")
        problems += [f"{other}: {status} in {name}. {detail.strip()}" for other, (status, detail) in rows.items()]
    problems += [] if required else ["the policy requires no class"]
    problems += [f"{n}: required, but it did not run" for n in required if not passed.get(n)]
    problems += [f"{n}: both required and optional" for n in required if named(optional, n)]
    problems += [f"{n}: named as optional, but there is no such test" for n in optional if not any(named([n], t) for t in tests)]
    return problems, {"found": len(tests), "passed": sum(passed.values()),
                      "required": {n: passed.get(n, 0) for n in required}, "notRun": skipped}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tests", type=Path, default=HERE.parents[2] / "tests")
    p.add_argument("--policy", type=Path, default=HERE.with_name("tests.json"))
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--worker", help=argparse.SUPPRESS)
    args = p.parse_args()
    sys.path.insert(0, str(args.tests.resolve().parent))  # Some tests import others as tests.NAME.
    if args.worker:
        return worker(args.tests, args.worker, args.out)
    args.out.unlink(missing_ok=True)
    found = discover(args.tests)
    with ThreadPoolExecutor(args.jobs) as pool:
        ran = dict(zip(found, pool.map(lambda name: run_class(args.tests, name), found)))
    problems, report = judge(found, ran, json.loads(args.policy.read_text()))
    for test, why in report["notRun"].items():
        print(f"NOT RUN {test}: {why}")
    print(f"{report['passed']} of {report['found']} tests passed, {len(report['notRun'])} optional ones did not run")
    if problems:
        print(*(f"REFUSED {x}" for x in problems), sep="\n", file=sys.stderr)
        return 1
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
