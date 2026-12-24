"""Paired timings of the engine before (B) and after (A) under PLAN.md, in Blood only.

Usage: taskset -c 7 python3 -B measure.py BUILD_DIR NEW_OUT.json [CASE...]
Takes about three minutes, because every pair runs alone on one vCPU. Exits 1 if a case is noisy or short.
"""
import importlib.util
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import workloads

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kit = load("kit_bench", "parity/tools/bench.py")
earlier = load("runtime_run", "experiments/comparison/runtime/run.py")  # its LOOP case and idle check. Runs nothing.
PAIRS = 40
TARGET_NS = 85_000_000


def ask(build, side, case, count):
    hosted = "token" in case
    packet = kit.request(case, count, max(20, count // 20))
    if hosted:
        packet["token"] = case["token"]
    row = kit.sample(build / f"{side}-{'hosted' if hosted else 'bench'}", packet)
    kit.validate(row, case, count)
    return row["elapsedNs"]


def pairs(build, a, b, cases, counts):
    found = {}
    rows = {c["id"]: [] for c in cases}
    for i in range(PAIRS):
        for case in cases:
            got = {}
            for side in ("ab" if i % 2 == 0 else "ba"):
                got[side] = ask(build, a if side == "a" else b, case, counts[case["id"]])
            rows[case["id"]].append((got["a"], got["b"]))
    for name, got in rows.items():
        ratios = [x / y for x, y in got]
        lo, hi = kit.interval(ratios)
        found[name] = {"ratio": round(kit.statistics.median(ratios), 4), "interval95": [round(lo, 4), round(hi, 4)],
                       "halves": [round(kit.statistics.median(r), 4) for r in (ratios[:PAIRS // 2], ratios[PAIRS // 2:])],
                       "medianA_ns": round(kit.statistics.median(x for x, _ in got) / counts[name], 1),
                       "medianB_ns": round(kit.statistics.median(y for _, y in got) / counts[name], 1),
                       "shortest_ms": round(min(min(p) for p in got) / 1e6, 1), "batches_ns": got}
    return found


def main():
    build, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    kit.check(not out.exists(), f"{out} exists")
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    kit.check(not git("status", "--porcelain", "--", "core", "adapters", "experiments/performance"), "Commit the plan and code first")
    base, new = (build / "COMMITS").read_text().split()
    kit.check(not git("diff", new, "--", "core", "adapters/bench", "experiments/performance/hosted"), "Build the current commit first")
    cores = os.sched_getaffinity(0)
    kit.check(len(cores) == 1, "Pin one CPU with taskset")
    core = f"cpu{min(cores)}"
    exes = sorted(p for p in build.glob("*-*") if p.is_file())
    hashes = {p.name: kit.digest(p) for p in exes}
    cases = kit.rows("tiny") + [earlier.LOOP] + workloads.cases() + [workloads.hosted()]
    if sys.argv[3:]:
        cases = [c for c in cases if c["id"] in sys.argv[3:]]
        kit.check(len(cases) == len(sys.argv[3:]), "Unknown case")
    load_before = earlier.quiet(core)
    counts = {}
    for case in cases:
        n = 20
        while True:
            t = min(ask(build, s, case, n) for s in ("new", "old", "new"))
            if t > 5_000_000:
                break
            n *= 8
        counts[case["id"]] = round(n * TARGET_NS / t)
    before, start = earlier.ticks(), time.time()
    aa = pairs(build, "new", "new", cases, counts)
    ab = pairs(build, "new", "old", cases, counts)
    after = earlier.ticks()
    kit.check(hashes == {p.name: kit.digest(p) for p in exes}, "A binary changed")
    verdicts = {}
    for name, x in ab.items():
        control, (lo, hi) = aa[name], x["interval95"]
        if min(x["shortest_ms"], control["shortest_ms"]) < 50:
            verdicts[name] = "recalibrate"
        elif control["interval95"][0] < 0.95 or control["interval95"][1] > 1.05:
            verdicts[name] = "noisy"
        else:
            verdicts[name] = "faster" if hi < 1 else "slower" if lo > 1 else "no finding"
    cpu = next(line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name"))
    kit.write_json(out, {"meaning": "A is new, B is old. A ratio under 1 means the new engine takes less time.",
                         "commits": {"old": base, "new": new}, "measured_at": git("rev-parse", "HEAD"), "hashes": hashes,
                         "cpu": cpu, "kernel": platform.release(), "core": core, "busyBefore": load_before,
                         "busyDuring": earlier.busy(before, after), "stealTicks": after[core][2] - before[core][2],
                         "seconds": round(time.time() - start, 1), "pairs": PAIRS, "counts": counts, "verdicts": verdicts,
                         "control": aa, "comparison": ab})
    for name in ab:
        print(f"{name:12} {verdicts[name]:12} new/old {ab[name]['ratio']:.3f} {ab[name]['interval95']}  "
              f"new/new {aa[name]['ratio']:.3f} {aa[name]['interval95']}  {ab[name]['medianB_ns']:.1f} -> {ab[name]['medianA_ns']:.1f} ns")
    return int(any(v in ("noisy", "recalibrate") for v in verdicts.values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        sys.exit(f"No valid comparison. {error}")
