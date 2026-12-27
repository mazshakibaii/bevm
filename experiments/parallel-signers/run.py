"""Paired timings of whole blocks on 1, 2 or 4 CPUs, BEVM (A) against REVM (B), under RULE.md.

Usage: taskset -c 3 python3 -B experiments/parallel-signers/run.py BIN_DIR CASES_DIR NEW_RESULTS_DIR      with -c 2,3 and -c 0-3 too
       python3 -B experiments/parallel-signers/run.py --check-only BIN_DIR CASES_DIR     compares the work and shows no time
BIN_DIR is the output of build.sh and CASES_DIR that of experiments/blocks/geth/run.sh. Every CPU that this process may use is used.
NEW_RESULTS_DIR/result.json keeps every batch. Exits 0 only for a valid run or a passed check. experiments/blocks/run.py does the rest.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


blocks = load("blocks_run", HERE.parent / "blocks/run.py")
cases = load("signer_cases", HERE / "cases.py")
shared, check, say = blocks.shared, blocks.check, blocks.say
one_run = shared.run_once

WORKLOADS = ("mixed", "spread")
# The CPUs of each run.
CPUS = {1: {3}, 2: {2, 3}, 4: {0, 1, 2, 3}}
REFUSALS = 20
THREADS = ("BLOOD_THREADS", "RAYON_NUM_THREADS")
MEANING = ("Whole in-memory blocks by two programs on one VM. With more than one CPU both recover all signers in parallel before the first "
           "transaction. A ratio under 1 means BEVM (A) took less time than REVM (B). Not an adoption result.")


def quiet(_core):
    """Every CPU of the machine is under 15% busy for 3 s."""
    end = time.monotonic() + 15
    while True:
        before = shared.ticks()
        time.sleep(3)
        after = shared.ticks()
        busy = {k: round((after[k][0] - before[k][0]) / max(1, after[k][1] - before[k][1]), 3) for k in after}
        if max(busy.values()) < 0.15:
            return busy
        if time.monotonic() >= end:
            raise shared.Busy(f"Machine is not quiet: {busy}")


def refused(exe, side, data, why, count):
    """The time of `count` refusals, which must be for the right reason."""
    t = blocks.execute(exe, data, 300, "refused", str(count))
    check(set(t) == {"elapsedNs", "iterations", "why"} and t["iterations"] == count, f"Bad timing line {t}")
    check(why["AB".index(side)] in t["why"], f"{exe} refused for {t['why']}")
    return t["elapsedNs"]


class Runner:
    """What one run adds to that of experiments/blocks: BEVM before this change on one CPU, and refused blocks."""

    def __init__(self, folder, case_dir, width):
        self.exes, self.before = {"A": folder / "bevm", "B": folder / "revm"}, folder / "before"
        self.dir, self.width = case_dir, width
        self.cases = [blocks.Case(case_dir, w, "whole") for w in WORKLOADS]
        self.files = {p.name: p for p in (self.before, HERE / "run.py", HERE / "cases.py", HERE / "RULE.md")}
        self.mixed = blocks.parse((case_dir / "mixed.json").read_bytes())
        early, header, self.pairs = cases.blocks(bytes.fromhex(self.mixed["blocks"][0][2:]))
        self.refusals = {name: (self.input([raw]), why) for name, raw, why in (early, header)}

    def input(self, raws):
        return json.dumps({**self.mixed, "blocks": ["0x" + raw.hex() for raw in raws]}).encode()

    def preflight(self):
        blocks.preflight(self.exes, self.dir, self.cases)
        for case in self.cases:
            blocks.batch(self.before, case, 1, 300)
        for side, exe in self.exes.items():
            got = blocks.execute(exe, self.input([raw for _, raw, _ in self.pairs]), 300, "check")["blocks"]
            check(len(got) == len(self.pairs), f"{len(got)} replies")
            for reply, (name, _, why) in zip(got, self.pairs):
                check(reply["status"] == "refused" and why["AB".index(side)] in reply["why"], f"{blocks.SIDES[side]}, {name}: {reply}")
            for data, why in self.refusals.values():
                refused(exe, side, data, why, 1)
        say("preflight", f"both refuse {len(self.pairs)} blocks for the first of their faults")

    def run_once(self, exes, all_cases, core, one, save):
        hashes = lambda: {k: blocks.digest(p) for k, p in self.files.items()}
        one["cpus"], one["files"] = self.width, hashes()
        status = one_run(exes, all_cases, core, one, save)
        if status == "valid":
            if self.width == 1:
                found = one["before"] = {}
                limits = {c.name: {self.exes["A"]: 300, self.before: 300} for c in all_cases}
                shared.stage("before", {"A": self.exes["A"], "B": self.before}, all_cases, one["iterations"], limits, found, save)
                if any(x["shortestNs"] < shared.FLOOR_NS for x in found.values()):
                    status = "inconclusive"
            self.refuse(one, save)
        check(one["files"] == hashes(), "A program, case or script changed during the run")
        return status

    def refuse(self, one, save):
        found = one["refused"] = {name: {"pairs": []} for name in self.refusals}
        for i in range(shared.PAIRS):
            for name, (data, why) in self.refusals.items():
                row = [None, None]
                for side in ("AB" if i % 2 == 0 else "BA"):
                    row["AB".index(side)] = refused(self.exes[side], side, data, why, REFUSALS)
                found[name]["pairs"].append(row)
            save()
        for name, x in found.items():
            x["quartilesNs"] = {blocks.SIDES[s]: [round(q / REFUSALS) for q in statistics.quantiles(times, n=4)] for s, times in zip("AB", zip(*x["pairs"]))}
            say("refused", f"{name}: quartiles for one block in ns {x['quartilesNs']}")
        save()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true", help="compare the work and stop")
    parser.add_argument("programs", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if not args.check_only and args.results is None:
        parser.error("NEW_RESULTS_DIR is required")
    try:
        for name in THREADS:
            check(name not in os.environ, f"Unset {name}, because the pinned CPUs decide")
        cpus = os.sched_getaffinity(0)
        runner = Runner(args.programs.resolve(strict=True), args.cases.resolve(strict=True), len(cpus))
        if not args.check_only:
            check(CPUS.get(len(cpus)) == cpus, f"Pin the CPUs of one run with taskset -c: {sorted(map(sorted, CPUS.values()))}")
            check(not args.results.exists(), f"{args.results} exists")
        runner.preflight()
        if args.check_only:
            say("ready", f"both programs did the same checked work on {len(cpus)} CPUs. No time was kept or shown")
            return 0
        shared.quiet, shared.run_once, blocks.MEANING, blocks.PRIMARY = quiet, runner.run_once, MEANING, "mixed whole"
        return blocks.measure(runner.exes, runner.dir, runner.cases, args.results.resolve(), f"cpu{max(cpus)}")
    except blocks.FAILURES as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
