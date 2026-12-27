"""Paired timings of signer recovery with four builds of libsecp256k1, under RULE.md.

Usage: taskset -c 3 python3 -B experiments/signatures/run.py BUILD_DIR NEW_RESULTS_DIR
       python3 -B experiments/signatures/run.py --check-only BUILD_DIR     compares the answers and shows no time
       python3 -B experiments/signatures/run.py --count BUILD_DIR          counts instructions with Callgrind and shows no time
BUILD_DIR is the output of build.sh. NEW_RESULTS_DIR/result.json keeps every batch. Exits 0 only for a valid run or a passed check.
Pilot, control, pairs, statistic and the machine checks are those of experiments/workloads/run.py, which this file loads.
There `gas` is the number of signatures, so `gasPerSecond` is signatures per second.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "workloads/run.py"
spec = importlib.util.spec_from_file_location("workloads_run", SHARED)
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
check, parse, digest = shared.check, shared.parse, shared.digest

PROGRAMS = ("old", "crate", "ours", "v3")
PAIRS = (("ours", "old"), ("crate", "old"), ("ours", "crate"), ("v3", "old"), ("v3", "ours"))
PRIMARY = "ours/old"
RECORD, COUNTS = 162, {"valid": (256, 256), "edge": (172, 96)}
FASTER, SLOWER = 0.98, 1.02
MEANING = "Signer recovery alone on one CPU of one VM. A ratio under 1 means that the first program of the pair took less time."
FAILURES = (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)
_say = shared.say


def say(stage, text):
    """The shared code names its two sides for the engines. Here they are the first and the second program of a pair."""
    _say(stage, text.replace("BEVM", "first").replace("REVM", "second"))


shared.say = say


class Case:
    """One pair of programs on the valid signatures, as the shared runner wants it."""

    def __init__(self, folder, first, second):
        self.name, self.exes = f"{first}/{second}", {"A": folder / "bin" / first, "B": folder / "bin" / second}
        self.data, self.gas = (folder / "cases/valid.bin").read_bytes(), [COUNTS["valid"][0]]


def execute(exe, data, limit, *args):
    r = subprocess.run([str(exe), *args], input=data, capture_output=True, timeout=limit)
    check(r.returncode == 0, f"{exe} {' '.join(args)}: exit {r.returncode}")
    return r.stdout


def batch(side, case, count, limit):
    """N timed passes in a new process, which compares every key after its timer. `side` is A or B."""
    start = time.monotonic_ns()
    t = parse(execute(case.exes[side], case.data, limit, str(count)))
    wall = time.monotonic_ns() - start
    check(set(t) == {"elapsedNs", "iterations", "signatures"} and all(type(v) is int for v in t.values()), f"Bad timing line {t}")
    check([t["iterations"], t["signatures"]] == [count, *case.gas], f"{case.name}: other work than asked for")
    check(0 < t["elapsedNs"] <= wall, f"{case.name}: the time does not fit in that of the process")
    return t["elapsedNs"], wall, None


shared.batch = batch


def answers(data):
    """What `recover check` has to print."""
    rows = [data[i:i + RECORD] for i in range(0, len(data), RECORD)]
    return b"".join(b"1 " + r[98:].hex().encode() + b"\n" if r[97] else b"0 \n" for r in rows)


def preflight(folder, programs):
    for name, (total, keys) in COUNTS.items():
        data = (folder / f"cases/{name}.bin").read_bytes()
        want = answers(data)
        check(len(data) == total * RECORD and sum(line[:1] == b"1" for line in want.splitlines()) == keys, f"{name}.bin has other cases")
        for program in programs:
            got = execute(folder / "bin" / program, data, 60, "check")
            check(got == want, f"{program} {name}: line {next((i for i, (g, w) in enumerate(zip(got.splitlines(), want.splitlines()), 1) if g != w), 'count')}")
        say("preflight", f"{name}: {total} answers, {keys} with a key, are those of Python in {', '.join(programs)}")


def instructions(folder, program):
    """For one signature, from two passes over the valid ones."""
    data = (folder / "cases/valid.bin").read_bytes()
    with tempfile.TemporaryDirectory() as temp:
        r = subprocess.run(["valgrind", "--tool=callgrind", f"--callgrind-out-file={temp}/out", "--toggle-collect=pass",
                            str(folder / "bin" / program), "1"], input=data, capture_output=True, timeout=600)
    found = re.search(rb"Collected : (\d+)", r.stderr)
    check(r.returncode == 0 and found and int(found[1]) > 0, f"{program}: no count")
    return int(found[1]) / (2 * COUNTS["valid"][0])


def verdict(low, high):
    return "faster" if high < FASTER else "slower" if low > SLOWER else "no difference that counts"


def measure(folder, cases, out, core):
    files = {**{p: folder / "bin" / p for p in PROGRAMS}, **{f"{c}.bin": folder / f"cases/{c}.bin" for c in COUNTS},
             "run.py": Path(__file__), "workloads/run.py": SHARED, "RULE.md": HERE / "RULE.md"}
    hashes = lambda: {k: digest(p) for k, p in files.items()}
    result = {"status": "running", "primary": PRIMARY, "meaning": MEANING, "commit": shared.commit()["commit"], "machine": shared.machine(core),
              "hashes": hashes(), "runs": []}
    out.mkdir(parents=True)

    def save():
        part = out / "result.part"
        part.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
        os.replace(part, out / "result.json")

    try:
        status = "control-failed"
        while status == "control-failed" and len(result["runs"]) < 2:
            idle = shared.quiet(core)
            result["runs"].append({"quietBefore": idle, "iterations": {}, "pilots": {}})
            say("run", f"{len(result['runs'])} of at most 2, {core}")
            status = shared.run_once({"A": "A", "B": "B"}, cases, core, result["runs"][-1], save)
        check(result["hashes"] == hashes(), "A program, input or script changed during the run")
        result["status"] = "inconclusive" if status == "control-failed" else status
        if status == "valid":
            result["verdicts"] = {k: verdict(*x["ci95"]) for k, x in result["runs"][-1]["comparison"].items()}
            say("verdict", ", ".join(f"{k}: {v}" for k, v in result["verdicts"].items()))
    except FAILURES as error:
        result["error"] = str(error)[-600:]
        result["status"] = "invalid" if not isinstance(error, shared.Busy) else "inconclusive" if result["runs"] else "not-started"
    save()
    say("result", f"{result['status']} {result.get('error', '')}".strip())
    return int(result["status"] != "valid")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true", help="compare the answers and stop")
    parser.add_argument("--count", action="store_true", help="count instructions and stop")
    parser.add_argument("build", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args(argv)
    untimed = args.check_only or args.count
    if not untimed and args.results is None:
        parser.error("NEW_RESULTS_DIR is required")
    try:
        folder = args.build.resolve(strict=True)
        cases = [Case(folder, *pair) for pair in PAIRS]
        if not untimed:
            cores = os.sched_getaffinity(0)
            check(len(cores) == 1, "Pin one CPU with taskset -c")
            check(not args.results.exists(), f"{args.results} exists")
        preflight(folder, PROGRAMS + (("archive",) if untimed else ()))
        if args.count:
            for program in (*PROGRAMS, "archive"):
                say("count", f"{program}: {instructions(folder, program):,.0f} instructions for each signature")
        if untimed:
            return 0
        return measure(folder, cases, args.results.resolve(), f"cpu{min(cores)}")
    except FAILURES as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
