"""Paired frame timings of BEVM (A) against the pinned REVM (B), under RULE.md.

Usage: taskset -c 7 python3 -B run.py BUILD_DIR NEW_OUT_DIR
Statistics, validation and tiny cases come from the frozen kit. The kit runner takes one count for every case and cannot
add a workload, so the pair loop is here. A failed control stops the run before any BEVM pair. Exits 0 on a clean screen.
"""
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("kit_bench", ROOT / "parity/tools/bench.py")
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)

# acc = 0, i = 1000, then acc += i * i and i -= 1 until i is 0. Returns acc as one word.
LOOP = {"id": "sum-squares", "fork": "Osaka", "gas": 50_000,
        "code": "0x5f6103e8" "5b80800282019150600190038060045750" "5f52" "60205ff3",
        "expected": {"status": "success", "gasLeft": 1_980, "output": "0x" + f"{0x13e5e51c:064x}"}}
CASES = kit.rows("tiny") + [LOOP]
PRIMARY = "sum-squares"
PAIRS = 50
TARGET_NS = 80_000_000  # for the faster engine, above the 50 ms floor
SOURCES = ["core", "workspace.blood", "adapters", "parity", "experiments/comparison/runtime"]


def warmup(case):
    return 1_000 if case["id"] == PRIMARY else 100_000


def ask(exe, case, count):
    """One batch in a new process. The adapter's own timer excludes start, parsing and warm-up."""
    row = kit.sample(exe, kit.request(case, count, warmup(case)))
    kit.validate(row, case, count)
    return row


def pairs_of(a, b, counts, pairs, log):
    exes = {"A": a, "B": b}
    rows = {c["id"]: [] for c in CASES}
    with log.open("x") as out:
        for i in range(pairs):
            for case in CASES:
                row = {"pair": i, "case": case["id"], "order": "AB" if i % 2 == 0 else "BA"}
                try:
                    for side in row["order"]:
                        row[side] = ask(exes[side], case, counts[case["id"]])
                finally:
                    out.write(json.dumps(row) + "\n")
                    out.flush()
                rows[case["id"]].append(row)
    mode = "AA" if a == b else "AB"
    found = {}
    for case in CASES:
        got = rows[case["id"]]
        name = case["id"]
        summary = kit.analyse(got, [case], pairs, counts[name], mode)["cases"][name]
        ratios = [r["A"]["elapsedNs"] / r["B"]["elapsedNs"] for r in got]
        summary["halves"] = [kit.statistics.median(ratios[:pairs // 2]), kit.statistics.median(ratios[pairs // 2:])]
        found[name] = summary
    return found


def compare(a, b, counts, pairs, out):
    a, b = Path(a), Path(b)
    hashes = {"A": kit.digest(a), "B": kit.digest(b)}
    kit.check(hashes["A"] != hashes["B"], "A and B are the same binary")
    out.mkdir(parents=True, exist_ok=True)
    result = {"status": "inconclusive", "pairs": pairs, "iterations": counts, "hashes": hashes,
              "aa": pairs_of(b, b, counts, pairs, out / "aa.jsonl")}
    if all(c["assessment"] == "noise-ok" for c in result["aa"].values()):
        ab = pairs_of(a, b, counts, pairs, out / "ab.jsonl")
        if all(c["assessment"] == "screen-only" for c in ab.values()):
            result.update(status="screen-only", ab=ab)
        else:
            result["reason"] = "a BEVM/REVM batch was under 50 ms"
    else:
        result["reason"] = "REVM against itself failed the gate"
    kit.check(hashes == {"A": kit.digest(a), "B": kit.digest(b)}, "A binary changed")
    return result


def ticks():
    """Busy and total ticks for each CPU, and steal."""
    rows = [line.split() for line in open("/proc/stat") if line.startswith("cpu") and line[3] != " "]
    return {r[0]: (sum(map(int, r[1:9])) - int(r[4]) - int(r[5]), sum(map(int, r[1:9])), int(r[8])) for r in rows}


def busy(before, after):
    return {k: round((after[k][0] - before[k][0]) / max(1, after[k][1] - before[k][1]), 3) for k in after}


def quiet(core, limit=15):
    """Wait for builds to finish. Refuse to measure on a busy machine."""
    end = time.monotonic() + limit
    while True:
        before = ticks()
        time.sleep(3)
        load = busy(before, ticks())
        others = [v for k, v in load.items() if k != core]
        if load[core] < 0.15 and sum(others) / len(others) < 0.25:
            return load
        kit.check(time.monotonic() < end, f"Machine is not quiet: {load}")


def main():
    build, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    kit.check(not git("status", "--porcelain", "--", *SOURCES), "Commit the rule and code first")
    cores = sorted(os.sched_getaffinity(0))
    kit.check(len(cores) == 1, "Pin one core with taskset")
    core = f"cpu{cores[0]}"
    bevm, revm, wrong = (build / n for n in ("bevm-bench", "revm-bench", "bevm-wrong"))
    try:
        ask(wrong, CASES[0], 100)
    except ValueError as error:
        kit.check("mismatch in status" in str(error), f"Wrong engine failed oddly: {error}")
    else:
        raise ValueError("The wrong engine was accepted")
    load = quiet(core)
    out.mkdir(parents=True)
    counts = {}
    for case in CASES:
        n = 200 if case["id"] == PRIMARY else 200_000
        fastest = min(ask(exe, case, n)["elapsedNs"] for _ in range(3) for exe in (bevm, revm)) / n
        counts[case["id"]] = max(1, round(TARGET_NS / fastest))
    cpu = next(line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name"))
    before, start = ticks(), time.time()
    result = compare(bevm, revm, counts, PAIRS, out)
    after = ticks()
    result.update(commit=git("rev-parse", "HEAD"), primary=PRIMARY, wrongEngine="refused",
                  warmup={c["id"]: warmup(c) for c in CASES}, seconds=round(time.time() - start, 1),
                  machine={"cpu": cpu, "kernel": platform.release(), "core": core, "quietBefore": load,
                           "busyDuring": busy(before, after), "stealTicks": after[core][2] - before[core][2]},
                  raw={p.name: kit.digest(p) for p in sorted(out.glob("*.jsonl"))})
    kit.write_json(out / "result.json", result)
    print(json.dumps(result, indent=2))
    return int(result["status"] != "screen-only")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        sys.exit(f"No valid comparison. {error}")
