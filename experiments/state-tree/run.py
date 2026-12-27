"""Time blocks with and without a state tree, under RULE.md.

Usage: taskset -c 3 python3 -B experiments/state-tree/run.py PROGRAM NEW_RESULTS.json     PROGRAM is BUILD_DIR/state-tree of build.sh
       python3 -B experiments/state-tree/run.py --check-only PROGRAM                      runs one block in each cell and shows no time
Progress goes to stdout with UTC times. NEW_RESULTS.json keeps every sample. Exits 0 only for a valid run or a passed check. The
statistic and the checks of the machine are those of experiments/workloads/run.py, which this file loads.
"""
import importlib.util
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent / "workloads/run.py"
spec = importlib.util.spec_from_file_location("workloads_run", SHARED)
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)
check, say = shared.check, shared.say

SMALL, LARGE = "10000", "1000000"
CELLS = ("whole", "tree", "again")
PROCESSES, BLOCKS, LIMIT = 3, 36, 180
# The name, and the cell above and below the line. The first one is the primary result.
RATIOS = (("tree, large / small", (LARGE, "tree"), (SMALL, "tree")), ("whole, large / small", (LARGE, "whole"), (SMALL, "whole")),
          ("tree / whole, small", (SMALL, "tree"), (SMALL, "whole")), ("tree / whole, large", (LARGE, "tree"), (LARGE, "whole")),
          ("control, small", (SMALL, "tree"), (SMALL, "again")), ("control, large", (LARGE, "tree"), (LARGE, "again")))
CLAIM = 2


def run(program, blocks, sizes):
    r = subprocess.run([str(program), str(blocks), *sizes], capture_output=True, timeout=LIMIT)
    check(r.returncode == 0, f"exit {r.returncode} {r.stderr[-400:].decode(errors='replace')}")
    got = shared.parse(r.stdout)
    check(got["blocks"] == blocks and list(got["sizes"]) == list(sizes), "The program ran something else")
    for size, row in got["sizes"].items():
        check(set(row) == {"root", *CELLS}, f"{size}: wrong fields")
        for cell in CELLS:
            check(len(row[cell]) == blocks and all(type(t) is int and t > 0 for t in row[cell]), f"{size} {cell}: a sample is missing")
    return got["sizes"]


def summary(processes):
    out = {}
    for name, above, below in RATIOS:
        parts = [[a / b for a, b in zip(p[above[0]][above[1]], p[below[0]][below[1]])] for p in processes]
        every = [r for part in parts for r in part]
        out[name] = {"ratio": round(statistics.median(every), 4), "ci95": [round(x, 4) for x in shared.interval(every)],
                     "processes": [round(statistics.median(part), 4) for part in parts]}
    return out


def verdict(ratios):
    """`valid`, or `inconclusive` if one of two equal cells was faster than the other. Then whether the claim holds."""
    low, high = shared.BAND
    steady = all(low <= x["ci95"][0] and x["ci95"][1] <= high for name, x in ratios.items() if name.startswith("control"))
    return ("valid", ratios[RATIOS[0][0]]["ci95"][1] < CLAIM) if steady else ("inconclusive", None)


def measure(program, out, core):
    files = {"state-tree": program, "run.py": Path(__file__), "workloads/run.py": SHARED, "RULE.md": HERE / "RULE.md"}
    hashes = lambda: {k: shared.digest(p) for k, p in files.items()}
    result = {"status": "not-started", "claim": None, **shared.commit(), "machine": shared.machine(core), "hashes": hashes(), "processes": []}
    try:
        result["quietBefore"] = shared.quiet(core)
        result["status"] = "invalid"
        before = shared.ticks()
        for n in range(PROCESSES):
            result["processes"].append(run(program, BLOCKS, (SMALL, LARGE)))
            say("run", f"{n + 1} of {PROCESSES} processes")
        after = shared.ticks()
        result["busy"], result["stealTicks"] = shared.load(before, after, core), after[core][2] - before[core][2]
        check(len({json.dumps([p[s]["root"] for s in (SMALL, LARGE)]) for p in result["processes"]}) == 1, "Two processes ended at different roots")
        check(result["hashes"] == hashes(), "The program or a script changed during the run")
        result["medianNs"] = {f"{cell} {size}": statistics.median(t for p in result["processes"] for t in p[size][cell])
                              for size in (SMALL, LARGE) for cell in CELLS}
        result["ratios"] = summary(result["processes"])
        result["status"], result["claim"] = verdict(result["ratios"])
        for name, x in result["ratios"].items():
            say("ratio", f"{name}: {x['ratio']:.3f}, 95% {x['ci95'][0]:.3f} to {x['ci95'][1]:.3f}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result["error"] = str(error)[-600:]
    out.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
    say("result", f"{result['status']}, the claim holds: {result['claim']} {result.get('error', '')}".strip())
    return int(result["status"] != "valid")


def main(args):
    try:
        if len(args) == 2 and args[0] == "--check-only":
            run(Path(args[1]).resolve(strict=True), 1, (SMALL, LARGE))
            say("ready", "every cell accepted the same blocks and ended at the root of a full rebuild. No time was kept or shown")
            return 0
        if len(args) != 2:
            print(__doc__, file=sys.stderr)
            return 2
        cores = os.sched_getaffinity(0)
        check(len(cores) == 1, "Pin one CPU with taskset -c")
        out = Path(args[1]).resolve()
        check(not out.exists() and out.parent.is_dir(), f"{out} exists, or its folder doesn't")
        return measure(Path(args[0]).resolve(strict=True), out, f"cpu{min(cores)}")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
