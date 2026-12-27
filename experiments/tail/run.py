"""Peak memory and the spread of single block times, BEVM (A) and REVM (B), under RULE.md.

Usage: taskset -c 3 python3 -B experiments/tail/run.py BUILD_DIR OLD_DIR CASES_DIR NEW_RESULTS_DIR
       python3 -B experiments/tail/run.py --check-only BUILD_DIR OLD_DIR CASES_DIR                    compares the work and shows no figure
       python3 -B experiments/tail/run.py --memory-only BUILD_DIR OLD_DIR CASES_DIR NEW_RESULTS_DIR   times nothing, so other work may run
The first three are the outputs of build.sh, old.sh and geth/run.sh. Progress goes to stdout with UTC times. NEW_RESULTS_DIR/result.json
keeps every sample. Exits 0 only for a valid run or a passed check. The comparison with Geth is that of experiments/blocks/run.py.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("blocks_run", HERE.parent / "blocks/run.py")
blocks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(blocks)
shared, check, say, parse, digest = blocks.shared, blocks.check, blocks.say, blocks.parse, blocks.digest

OSAKA = blocks.WORKLOADS
READS = "reads"
SIDES = {"A": "bevm", "B": "revm"}
OLD = {"before": 1171, "after": 671}
# The two blocks for the old programs, and the start of the right answer to each.
OLD_REPLIES = {"old": '[{"status":"accepted"}]', "refused": '[{"status":"invalid","name":"INVALID_GAS_USED"}]'}
MEMORY_RUNS, FLOOR_KB = 7, 2_000
PROCESSES, ROUNDS, QUARTERS = 10, 200, 4
LIMIT = 1200
BANDS = {"median": 0.05, "p99": 0.10}
FIXED_BAND, OTHERS = 1.05, 0.10
RESAMPLES, SEED = 5000, 20261223
MEANING = ("Four synthetic blocks, one at a time, by two programs on one VM and one CPU. A ratio over 1 means BEVM (A) took longer than REVM (B). "
           "No real traffic, disk or long-lived process. Not an adoption result.")


def process(starter, exe, args, path, long=False, limit=LIMIT):
    """One run with the file as its input. Returns the first MB of its output, its peak in kB, its forced switches and the time around it.
    `long` gives the program a name of over 64 letters, which can move everything that it puts in memory."""
    with open(path, "rb") as source, tempfile.TemporaryFile() as out:
        start = time.monotonic_ns()
        r = subprocess.run([str(starter), str(limit), "./" * (32 if long else 1) + exe.name, *args], cwd=exe.parent, stdin=source, stdout=out,
                           stderr=subprocess.PIPE)
        wall = time.monotonic_ns() - start
        said, _, used = r.stderr.rpartition(b"\n")
        check(r.returncode == 0, f"{exe} {' '.join(args)}: failed. {said[-400:].decode(errors='replace')}")
        out.seek(0)
        return (out.read(1 << 20), *map(int, used.split()), wall)


def pinned(folder):
    listed = [line.split("  ") for line in (HERE / "geth/SHA256SUMS").read_text().splitlines()]
    check({n for _, n in listed} == {f"{READS}{end}" for end in (".json", ".geth.json", ".old.json", ".refused.json")}, "SHA256SUMS lists other files")
    for want, name in listed:
        check(digest(folder / name) == want, f"{name} is not the pinned input")


def preflight(exes, folder):
    """Compare the work with Geth's. Returns the gas and hash of each block, and why REVM's program refuses `reads`."""
    pinned(folder)
    blocks.preflight({side: exes[name] for side, name in SIDES.items()}, folder, [])
    want = {w: parse((folder / f"{w}.geth.json").read_bytes()) for w in (*OSAKA, READS)}
    data = (folder / f"{READS}.json").read_bytes()
    blocks.agree("BEVM", READS, blocks.execute(exes["bevm"], data, 300, "check"), want[READS])
    say("preflight", f"{READS}: BEVM has the {len(want[READS]['receipts'])} receipts, {len(want[READS]['post'])} accounts and roots of Geth")
    reply = blocks.execute(exes["revm"], data, 300, "check")["blocks"]
    check(len(reply) == 1 and reply[0]["status"] == "refused", f"REVM's program doesn't refuse {READS}, so RULE.md needs its figures too")
    say("preflight", f"{READS}: REVM's program can't run it. {reply[0]['why']}")
    facts = {w: {"gasUsed": x["gasUsed"], "hash": x["hash"]} for w, x in want.items()}
    for w, fact in facts.items():  # One block in each mode, so that a broken program stops here. Its time is thrown away.
        for name in runners(w):
            for mode in ("load", "once"):
                peak_of(exes, name, mode, folder, w, fact)
            timed(exes, name, folder, w, fact, 1)
    for name in OLD:
        for mode in OLD_REPLIES:
            peak_of(exes, name, mode, folder, READS, facts[READS])
    return facts, reply[0]["why"]


def runners(workload):
    return ("bevm",) if workload == READS else tuple(SIDES.values())


def peak_of(exes, name, mode, folder, workload, fact, long=False):
    """The peak of one new process in kB."""
    if mode in OLD_REPLIES:
        out, peak, _, _ = process(exes["starter"], exes[name], [], folder / f"{workload}.{mode}.json", long)
        want = f'{{"id":"{workload}","blocks":{OLD_REPLIES[mode]},' + (f'"head":"{fact["hash"]}",' if mode == "old" else "")
        check(out.startswith(want.encode()), f"{name} {mode}: another result")
    else:
        out, peak, _, _ = process(exes["starter"], exes[name], [mode], folder / f"{workload}.json", long)
        check(parse(out) == ({} if mode == "load" else fact), f"{name} {workload} {mode}: another result")
    return peak


def memory(exes, folder, facts, found, save):
    plan = [(name, mode, w) for w in facts for name in runners(w) for mode in ("load", "once")] + [(name, mode, READS) for name in OLD for mode in OLD_REPLIES]
    found.update({"starterKb": [], "rows": [{"program": n, "mode": m, "workload": w, "peakKb": []} for n, m, w in plan]})
    for i in range(MEMORY_RUNS):
        found["starterKb"].append(process(exes["starter"], Path("/bin/true"), [], os.devnull)[1])
        check(found["starterKb"][-1] < FLOOR_KB, f"The starter alone shows {found['starterKb'][-1]} kB, so no peak can be trusted")
        for row in found["rows"]:
            row["peakKb"].append(peak_of(exes, row["program"], row["mode"], folder, row["workload"], facts[row["workload"]], long=i % 2 == 1))
        save()
    for row in found["rows"]:
        kb = row["peakKb"]
        row["medianMb"], row["minMb"], row["maxMb"] = (round(x / 1024, 1) for x in (statistics.median(kb), min(kb), max(kb)))
        text = f"{row['workload']} {row['program']} {row['mode']}: {row['medianMb']} MB, {row['minMb']} to {row['maxMb']}"
        if row["mode"] == "refused":
            row["repeated"] = row["minMb"] * 0.99 <= OLD[row["program"]] <= row["maxMb"] * 1.01
            text += f", old figure {OLD[row['program']]} {'repeated' if row['repeated'] else 'not repeated'}"
        say("memory", text)
    save()


def timed(exes, name, folder, workload, fact, rounds):
    """The time of each of `rounds` blocks and of the fixed work before it, in one new process."""
    out, _, switches, wall = process(exes["starter"], exes[name], ["whole", str(rounds)], folder / f"{workload}.json")
    t = parse(out)
    check(set(t) == {"gasUsed", "hash", "blockNs", "fixedNs"}, f"Bad timing line {sorted(t)}")
    check({k: t[k] for k in fact} == fact, f"{name} {workload}: another block ran")
    for part, count in (("blockNs", rounds), ("fixedNs", rounds * QUARTERS)):
        check(len(t[part]) == count and all(type(x) is int and x > 0 for x in t[part]), f"{name} {workload}: {part} needs {count} times")
    check(sum(t["blockNs"]) + sum(t["fixedNs"]) <= wall, f"{name} {workload}: the times do not fit in that of the process")
    return {"blockNs": t["blockNs"], "fixedNs": t["fixedNs"], "forcedSwitches": switches}


def percentile(rising, p):
    return rising[-(-p * len(rising) // 100) - 1]


def figures(lists):
    rising = sorted(x for one in lists for x in one)
    return {"median": percentile(rising, 50), "p95": percentile(rising, 95), "p99": percentile(rising, 99), "max": rising[-1]}


def resampled(lists, seed):
    r = random.Random(seed)
    return [figures(r.choices(lists, k=len(lists))) for _ in range(RESAMPLES)]


def middle(draws):
    draws = sorted(draws)
    return [draws[124], draws[4874]]


def summary(runs):
    """What one program did on one workload, from its processes."""
    lists = [r["blockNs"] for r in runs]
    all_of, draws = figures(lists), resampled(lists, SEED)
    fixed = figures([r["fixedNs"][QUARTERS:] for r in runs])
    places = [statistics.median(x) for x in zip(*lists)]
    slow = [n for one in lists for n, x in enumerate(one) if x > all_of["p99"]]
    return {"ns": all_of, "ci95": {k: middle([d[k] for d in draws]) for k in all_of}, "p99OverMedian": round(all_of["p99"] / all_of["median"], 4),
            "fixedNs": fixed, "fixedP99OverMedian": round(fixed["p99"] / fixed["median"], 4),
            "slowest": len(slow), "slowestOfTheProgram": sum(places[n] > all_of["p95"] for n in slow), "slowestPlace": places.index(max(places))}, draws


def times(exes, folder, facts, found, save, core):
    raw = found["raw"] = {w: {name: [] for name in runners(w)} for w in facts}
    before, start = shared.ticks(), time.monotonic()
    for i in range(PROCESSES):
        for w, fact in facts.items():
            for name in runners(w)[::-1 if i % 2 else 1]:
                raw[w][name].append(timed(exes, name, folder, w, fact, ROUNDS))
        save()
        minutes = (time.monotonic() - start) / 60
        say("times", f"round {i + 1} of {PROCESSES}, about {minutes / (i + 1) * (PROCESSES - i - 1):.0f} minutes left")
    after = shared.ticks()
    found.update({"seconds": round(time.monotonic() - start, 1), "busy": shared.load(before, after, core), "stealTicks": after[core][2] - before[core][2],
                  "workloads": {}, "control": {}})
    bad = [] if found["busy"]["others"] < OTHERS else ["other work on the machine"]
    for w in facts:
        rows, draws = {}, {}
        for name in raw[w]:
            rows[name], draws[name] = summary(raw[w][name])
            if rows[name]["fixedP99OverMedian"] > FIXED_BAND:
                bad.append(f"the fixed work of {name} on {w}")
        if len(rows) == 2:
            rows["ratio"] = {k: [rows["bevm"]["ns"][k] / rows["revm"]["ns"][k], *middle([a[k] / b[k] for a, b in zip(draws["bevm"], draws["revm"])])]
                             for k in rows["bevm"]["ns"]}
            even, odd = (figures([r["blockNs"] for r in raw[w]["revm"][part::2]]) for part in (0, 1))
            found["control"][w] = {k: round(even[k] / odd[k], 4) for k in BANDS}
            bad += [f"{k} of REVM against itself on {w}" for k, band in BANDS.items() if abs(even[k] / odd[k] - 1) > band]
        found["workloads"][w] = rows
        for name in raw[w]:
            x = rows[name]
            say("times", f"{w} {name}: " + ", ".join(f"{k} {v / 1e6:.2f} ms" for k, v in x["ns"].items())
                + f". Fixed work p99 / median {x['fixedP99OverMedian']:.3f}. {x['slowestOfTheProgram']} of the {x['slowest']} slowest are the program's")
    save()
    if bad:
        found["failed"] = bad
        say("control", f"failed: {', '.join(bad)}")
    return "inconclusive" if bad else "valid"


def measure(exes, folder, out, core):
    files = {**exes, **{f"{p.parent.name}/{p.name}": p for p in (HERE / "run.py", HERE / "RULE.md", HERE / "samples.patch", HERE / "starter.c", Path(blocks.__file__), blocks.SHARED)},
             **{p.name: p for p in (*(folder / f"{w}.json" for w in (*OSAKA, READS)), *(folder / f"{READS}.{mode}.json" for mode in OLD_REPLIES))}}
    hashes = lambda: {k: digest(p) for k, p in files.items()}
    result = {"status": "running", "primary": {"memory": "reads bevm once, medianMb", "times": "mixed ratio p99"}, "meaning": MEANING, **blocks.commit(),
              "machine": {**shared.machine(core or "cpu0"), "core": core, "hugePages": Path("/sys/kernel/mm/transparent_hugepage/enabled").read_text().strip()},
              "hashes": hashes()}
    out.mkdir(parents=True)

    def save():
        part = out / "result.part"
        part.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
        os.replace(part, out / "result.json")

    try:
        result["facts"], result["revmRefusesReads"] = preflight(exes, folder)
        memory(exes, folder, result["facts"], result.setdefault("memory", {}), save)
        status = "valid"
        if core:
            result["quietBefore"] = shared.quiet(core)
            status = times(exes, folder, result["facts"], result.setdefault("times", {}), save, core)
        check(result["hashes"] == hashes(), "A binary, input or script changed during the run")
        result["status"] = status
    except shared.Busy as error:
        result.update(status="inconclusive", error=str(error))
    except blocks.FAILURES as error:
        result.update(status="invalid", error=str(error)[-600:])
    save()
    say("result", f"{result['status']} for {'memory and times' if core else 'memory alone'} {result.get('error', '')}".strip())
    return int(result["status"] != "valid")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    only = parser.add_mutually_exclusive_group()
    only.add_argument("--check-only", action="store_true", help="compare the work and stop")
    only.add_argument("--memory-only", action="store_true", help="time nothing")
    parser.add_argument("build", type=Path)
    parser.add_argument("old", type=Path)
    parser.add_argument("cases", type=Path)
    parser.add_argument("results", type=Path, nargs="?")
    args = parser.parse_args(argv)
    if not args.check_only and args.results is None:
        parser.error("NEW_RESULTS_DIR is required")
    try:
        paths = {**{n: args.build / f"{n}/{n}-blocks" for n in SIDES.values()}, **{n: args.old / n for n in OLD}, "starter": args.build / "starter"}
        exes = {n: p.resolve(strict=True) for n, p in paths.items()}
        check(len({digest(p) for p in exes.values()}) == len(exes), "Two of the programs are the same binary")
        folder = args.cases.resolve(strict=True)
        if args.check_only:
            preflight(exes, folder)
            say("ready", "every program did the checked work. No figure was kept or shown")
            return 0
        check(not args.results.exists(), f"{args.results} exists")
        cores = os.sched_getaffinity(0)
        check(args.memory_only or len(cores) == 1, "Pin one CPU with taskset -c")
        return measure(exes, folder, args.results.resolve(), None if args.memory_only else f"cpu{min(cores)}")
    except blocks.FAILURES as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
