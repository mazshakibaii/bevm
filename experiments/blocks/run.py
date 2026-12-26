"""Paired timings of whole blocks, BEVM (A) against REVM (B), under RULE.md.

Usage: taskset -c 3 python3 -B experiments/blocks/run.py BEVM REVM CASES_DIR NEW_RESULTS_DIR
       python3 -B experiments/blocks/run.py --check-only BEVM REVM CASES_DIR     compares the work and shows no time
CASES_DIR is the output of geth/run.sh. Progress goes to stdout with UTC times. NEW_RESULTS_DIR/result.json keeps every batch.
Exits 0 only for a valid run or a passed check. Pilot, control, pairs, statistic and the machine checks are those of
experiments/workloads/run.py, which this file loads.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "workloads/run.py"
spec = importlib.util.spec_from_file_location("workloads_run", SHARED)
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
check, say, parse, digest, quantity = shared.check, shared.say, shared.parse, shared.digest, shared.quantity

WORKLOADS = ("mixed", "spread", "large")
PARTS = ("whole", "rootless")
PRIMARY = "mixed whole"
SIDES = {"A": "BEVM", "B": "REVM"}
VALUES = ("hash", "gasUsed", "stateRoot", "receiptsRoot", "receipts", "requests")
MEANING = ("Whole in-memory blocks by two programs on one VM. A ratio under 1 means BEVM (A) took less time than REVM (B). `whole` "
           "includes a state root from every account, and `rootless` leaves it out. No disk, network or consensus. Not an adoption result.")
FAILURES = (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError)


class Case:
    """One part of one workload, as the shared runner wants it."""

    def __init__(self, folder, workload, part):
        self.name, self.workload, self.part = f"{workload} {part}", workload, part
        self.data = (folder / f"{workload}.json").read_bytes()
        want = parse((folder / f"{workload}.geth.json").read_bytes())
        self.hash, self.gas = want["hash"], [want["gasUsed"]]


def execute(exe, data, limit, *args):
    r = subprocess.run([str(exe), *args], input=data, capture_output=True, timeout=limit)
    check(r.returncode == 0, f"{exe} {' '.join(args)}: exit {r.returncode} {r.stderr[-400:].decode(errors='replace')}")
    return parse(r.stdout)


def batch(exe, case, count, limit):
    """N timed blocks in a new process. The programs compare every block with its header, whose hash is that of Geth."""
    start = time.monotonic_ns()
    t = execute(exe, case.data, limit, case.part, str(count))
    wall = time.monotonic_ns() - start
    check(set(t) == {"elapsedNs", "iterations", "gasUsed", "hash"}, f"Bad timing line {sorted(t)}")
    check(type(t["iterations"]) is int and t["iterations"] == count, f"{case.name}: {t['iterations']} blocks instead of {count}")
    check([t["gasUsed"]] == case.gas and t["hash"] == case.hash, f"{case.name}: another block ran")
    check(type(t["elapsedNs"]) is int and 0 < t["elapsedNs"] <= wall, f"{case.name}: the time does not fit in that of the process")
    return t["elapsedNs"], wall, None


# The shared pilot and pairs call `batch` by this name.
shared.batch = batch


def state(accounts):
    """An allocation with numbers instead of their many spellings."""
    out = {}
    for at, a in accounts.items():
        check(set(a) == {"nonce", "balance", "code", "storage"}, "Wrong account fields")
        slots = shared.unique([(quantity(k), quantity(v)) for k, v in a["storage"].items()])
        check(all(slots.values()), "A zero slot is listed")
        out[shared.octets(at, 20)] = (quantity(a["nonce"]), quantity(a["balance"]), shared.octets(a["code"]), slots)
    check(len(out) == len(accounts), "An account is listed twice")
    return out


def agree(side, name, reply, want):
    """Refuse the reply of one program unless it is what Geth found, value by value, and each fault is refused for its reason."""
    blocks = reply["blocks"]
    check(len(blocks) == 1 + len(want["refused"]), f"{side} {name}: {len(blocks)} replies")
    first = blocks[0]
    check(first["status"] == "accepted", f"{side} {name}: {first}")
    for field in VALUES:
        check(type(first[field]) is type(want[field]) and first[field] == want[field], f"{side} {name}: {field} is not that of Geth")
    check(state(first["post"]) == state(want["post"]), f"{side} {name}: the state is not that of Geth")
    for got, fault in zip(blocks[1:], want["refused"]):
        check(got["status"] == "refused" and fault[side.lower()] in got["why"], f"{side} {name}, {fault['fault']}: {got}")


def preflight(exes, folder, cases):
    listed = [line.split("  ") for line in (HERE / "geth/SHA256SUMS").read_text().splitlines()]
    check({n for _, n in listed} == {f"{w}{end}" for w in (*WORKLOADS, "faults") for end in (".json", ".geth.json")}, "SHA256SUMS lists other files")
    for want, name in listed:
        check(digest(folder / name) == want, f"{name} is not the pinned input")
    for name in (*WORKLOADS, "faults"):
        want = parse((folder / f"{name}.geth.json").read_bytes())
        for side, exe in exes.items():
            agree(SIDES[side], name, execute(exe, (folder / f"{name}.json").read_bytes(), 300, "check"), want)
        say("preflight", f"{name}: {len(want['receipts'])} receipts, {len(want['requests'])} request, {len(want['post'])} accounts and "
                         f"the roots are those of Geth, {len(want['refused'])} faults refused by both")
    for case in cases:  # One block for each part, so that a broken program stops here. Its time is thrown away.
        for exe in exes.values():
            batch(exe, case, 1, 300)


def commit():
    """The checkout, and what differs from it in the engine, the native library or an experiment."""
    git = lambda *args: subprocess.run(["git", *args], cwd=HERE, text=True, capture_output=True, check=True).stdout.rstrip()
    return {"commit": git("rev-parse", "HEAD"), "changed": git("status", "--porcelain", "--", ":/core", ":/standalone", ":/experiments").splitlines()}


def measure(exes, folder, cases, out, core):
    files = {"bevm": exes["A"], "revm": exes["B"], "run.py": Path(__file__), "workloads/run.py": SHARED, "RULE.md": HERE / "RULE.md",
             **{f"{w}.json": folder / f"{w}.json" for w in WORKLOADS}}
    hashes = lambda: {k: digest(p) for k, p in files.items()}
    result = {"status": "running", "primary": PRIMARY, "meaning": MEANING, **commit(), "machine": shared.machine(core),
              "hashes": hashes(), "gas": {c.name: c.gas[0] for c in cases}, "runs": []}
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
            status = shared.run_once(exes, cases, core, result["runs"][-1], save)
        check(result["hashes"] == hashes(), "A binary, input or script changed during the run")
        result["status"] = "inconclusive" if status == "control-failed" else status
    except FAILURES as error:
        result["error"] = str(error)[-600:]
        result["status"] = "invalid" if not isinstance(error, shared.Busy) else "inconclusive" if result["runs"] else "not-started"
    save()
    say("result", f"{result['status']} {result.get('error', '')}".strip())
    return int(result["status"] != "valid")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check-only", action="store_true", help="compare the work and stop")
    parser.add_argument("bevm", type=Path)
    parser.add_argument("revm", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if not args.check_only and args.results is None:
        parser.error("NEW_RESULTS_DIR is required")
    try:
        exes = {"A": args.bevm.resolve(strict=True), "B": args.revm.resolve(strict=True)}
        check(digest(exes["A"]) != digest(exes["B"]), "BEVM and REVM are the same binary")
        folder = args.cases.resolve(strict=True)
        cases = [Case(folder, w, p) for w in WORKLOADS for p in PARTS]
        if not args.check_only:
            cores = os.sched_getaffinity(0)
            check(len(cores) == 1, "Pin one CPU with taskset -c")
            check(not args.results.exists(), f"{args.results} exists")
        preflight(exes, folder, cases)
        if args.check_only:
            say("ready", "both programs did the same checked work. No time was kept or shown")
            return 0
        return measure(exes, folder, cases, args.results.resolve(), f"cpu{min(cores)}")
    except FAILURES as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
