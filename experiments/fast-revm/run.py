"""Paired timings of BEVM against two builds of REVM on whole transaction sequences, under RULE.md.

Usage: taskset -c 3 python3 -B experiments/fast-revm/run.py BEVM REVM_OLD REVM_FAST CASES_DIR NEW_RESULTS_DIR
       python3 -B experiments/fast-revm/run.py --check-only BEVM REVM_OLD REVM_FAST CASES_DIR     compares the work and shows no time
CASES_DIR is the output of generate.py. Progress goes to stdout with UTC times. NEW_RESULTS_DIR/result.json keeps every batch.
Exits 0 only for a valid run or a passed check. Pilot, control, pairs, statistic and the machine checks are those of
experiments/workloads/run.py, which this file loads.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "workloads/run.py"
spec = importlib.util.spec_from_file_location("workloads_run", SHARED)
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
check, say, parse, digest = shared.check, shared.say, shared.parse, shared.digest

PINS = HERE / "geth.json"
CASES = (*shared.CASES, "crowd", "spread")
PROGRAMS = {"bevm": "BEVM", "old": "old REVM", "fast": "fast REVM"}
COMPARISONS = {"fast": ("bevm", "fast"), "old": ("bevm", "old"), "builds": ("old", "fast")}
PRIMARY = "block in fast"
MEANING = ("Warm in-memory execution by three programs on one VM. A ratio under 1 means that the first program of a comparison took less "
           "time than the second. No cold starts, disk, state roots or signatures. Not an adoption result.")
FAILURES = (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)


def found(name, rows):
    """What the pins hold of one workload: its gas, and a digest of every receipt and state, however they are spelled."""
    total, gas = hashlib.sha256(), 0
    for row in rows:
        receipt = shared.receipt(row)
        check(receipt["id"].startswith(f"{name}-"), f"{receipt['id']} is not a transaction of {name}")
        gas += receipt["gasUsed"]
        total.update(json.dumps(receipt, sort_keys=True).encode() + b"\n")
    return {"gasUsed": gas, "replies": total.hexdigest()}


def preflight(exes, cases, pins):
    check(list(pins) == list(CASES), "geth.json lists other workloads")
    for case in cases:
        check(hashlib.sha256(case.data).hexdigest() == pins[case.name]["input"], f"{case.name}.jsonl is not the pinned input")
        for name, exe in exes.items():
            got = found(case.name, map(parse, shared.batch(exe, case, 1, 300)[2]))
            check(all(pins[case.name][k] == v for k, v in got.items()), f"{case.name}: {PROGRAMS[name]} differs from Geth")
        say("preflight", f"{case.name}: {len(case.ids)} transactions, {sum(case.gas)} gas, all three programs agree with Geth")


def commit():
    """The checkout, and what differs from it in the engine, the pins of REVM or an experiment."""
    git = lambda *args: subprocess.run(["git", *args], cwd=HERE, text=True, capture_output=True, check=True).stdout.rstrip()
    return {"commit": git("rev-parse", "HEAD"), "changed": git("status", "--porcelain", "--", ":/core", ":/adapters", ":/experiments").splitlines()}


def compare(names, exes, cases, core, one, save):
    """One comparison with at most one repeat. Returns its status and why it stopped, if it did."""
    first, second = (PROGRAMS[n] for n in names)
    # The shared runner calls its two programs BEVM and REVM.
    shared.say = lambda stage, text: say(stage, text.replace("REVM", second).replace("BEVM", first) if stage == "pilot" else text)
    try:
        for turn in (1, 2):
            one["runs"].append({"quietBefore": shared.quiet(core), "iterations": {}, "pilots": {}})
            say("run", f"{first} against {second}, {turn} of at most 2, {core}")
            status = shared.run_once({"A": exes[names[0]], "B": exes[names[1]]}, cases, core, one["runs"][-1], save)
            if status != "control-failed":
                return status, None
        return "inconclusive", None
    except shared.Busy as error:
        return "inconclusive" if one["runs"] else "not-started", str(error)
    except FAILURES as error:
        return "invalid", str(error)[-600:]
    finally:
        shared.say = say


def measure(exes, folder, cases, out, core):
    files = {**exes, "run.py": Path(__file__), "workloads/run.py": SHARED, "RULE.md": HERE / "RULE.md", "geth.json": PINS,
             **{f"{c.name}.jsonl": folder / f"{c.name}.jsonl" for c in cases}}
    hashes = lambda: {k: digest(p) for k, p in files.items()}
    result = {"status": "running", "primary": PRIMARY, "meaning": MEANING, **commit(), "machine": shared.machine(core), "hashes": hashes(),
              "gas": {c.name: sum(c.gas) for c in cases}, "comparisons": {}}
    out.mkdir(parents=True)

    def save():
        part = out / "result.part"
        part.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
        os.replace(part, out / "result.json")

    for label, names in COMPARISONS.items():
        one = result["comparisons"][label] = {"status": "running", "programs": names, "runs": []}
        one["status"], error = compare(names, exes, cases, core, one, save)
        if one["status"] != "invalid" and result["hashes"] != hashes():
            one["status"], error = "invalid", "A binary, input or script changed during the run"
        if error:
            one["error"] = error
        save()
        say("result", f"{label}: {one['status']} {error or ''}".strip())
        if one["status"] in ("invalid", "not-started"):
            break
    seen = [one["status"] for one in result["comparisons"].values()]
    result["status"] = next((s for s in ("invalid", "not-started", "inconclusive") if s in seen), "valid")
    save()
    say("result", result["status"])
    return int(result["status"] != "valid")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true", help="compare the work and stop")
    for name in (*PROGRAMS, "cases"):
        parser.add_argument(name, type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if not args.check_only and args.results is None:
        parser.error("NEW_RESULTS_DIR is required")
    try:
        exes = {name: getattr(args, name).resolve(strict=True) for name in PROGRAMS}
        check(len(set(map(digest, exes.values()))) == 3, "Two of the programs are the same binary")
        folder = args.cases.resolve(strict=True)
        cases = [shared.Workload(folder, name) for name in CASES]
        if not args.check_only:
            cores = os.sched_getaffinity(0)
            check(len(cores) == 1, "Pin one CPU with taskset -c")
            check(not args.results.exists(), f"{args.results} exists")
        preflight(exes, cases, parse(PINS.read_bytes()))
        if args.check_only:
            say("ready", "all three programs did the same work as Geth. No time was kept or shown")
            return 0
        return measure(exes, folder, cases, args.results.resolve(), f"cpu{min(cores)}")
    except FAILURES as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
