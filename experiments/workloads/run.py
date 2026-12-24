"""Paired timings of BEVM (A) against the pinned REVM (B) on whole transaction sequences, under RULE.md.

Usage: taskset -c 3 python3 -B experiments/workloads/run.py BEVM REVM CASES_DIR NEW_RESULTS_DIR
       python3 -B experiments/workloads/run.py --check-only BEVM REVM CASES_DIR     compares the work, times nothing
Progress goes to stdout with UTC times. NEW_RESULTS_DIR/result.json keeps every batch and is saved after each round.
Exits 0 only for a valid run or a passed check.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CHECKER = HERE / "fixtures/check.py"
CASES = ("eth", "transfer", "swap", "block")
PRIMARY = "block"
SIDES = {"A": "BEVM", "B": "REVM"}
PAIRS = 36
FLOOR_NS, TARGET_NS = 50_000_000, 105_000_000
PILOT_NS, PILOTS = 10_000_000, 8
BAND = (0.95, 1.05)
RESAMPLES, SEED = 5000, 20261223
MEANING = ("Warm in-memory execution by two adapters on one VM. A ratio under 1 means BEVM (A) took less time than REVM (B). "
           "No cold starts, disk, state roots or signatures. Not an adoption result.")


class Busy(ValueError):
    """The machine is not quiet, so nothing was timed."""


def check(ok, label):
    if not ok:
        raise ValueError(label)


def say(stage, text):
    print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {stage} {text}", flush=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unique(pairs):
    found = dict(pairs)
    check(len(found) == len(pairs), "A JSON key appears twice")
    return found


def parse(line):
    row = json.loads(line, object_pairs_hook=unique)
    check(isinstance(row, dict), "A JSON object is required")
    return row


def quantity(text):
    check(isinstance(text, str) and re.fullmatch("0x[0-9a-fA-F]+", text), f"Bad quantity {text!r}")
    return int(text, 16)


def octets(text, size=None):
    check(isinstance(text, str) and re.fullmatch("0x([0-9a-fA-F]{2})*", text), f"Bad bytes {str(text)[:80]!r}")
    check(size is None or len(text) == 2 + 2 * size, f"Bad length {text!r}")
    return text.lower()


def account(a):
    check(set(a) == {"nonce", "balance", "code", "storage"}, "Wrong account fields")
    slots = unique([(quantity(k), quantity(v)) for k, v in a["storage"].items()])
    check(all(slots.values()), "A zero slot is listed in post")
    return {"nonce": quantity(a["nonce"]), "balance": quantity(a["balance"]), "code": octets(a["code"]), "storage": slots}


def receipt(row):
    """One accepted reply with its numbers and hex in one spelling. The order of logs and topics is kept."""
    check(set(row) == {"id", "status", "output", "gasUsed", "success", "logs", "post"}, f"Wrong reply fields {sorted(row)}")
    check(row["status"] == "accepted" and row["success"] is True, f"{row['id']} is not a success")
    check(type(row["gasUsed"]) is int and row["gasUsed"] > 0, f"{row['id']} has a bad gasUsed")
    for log in row["logs"]:
        check(set(log) == {"address", "topics", "data"}, "Wrong log fields")
    return {"id": row["id"], "gasUsed": row["gasUsed"], "output": octets(row["output"]),
            "logs": [(octets(x["address"], 20), [octets(t, 32) for t in x["topics"]], octets(x["data"])) for x in row["logs"]],
            "post": unique([(octets(k, 20), account(v)) for k, v in row["post"].items()])}


class Workload:
    """One input file, and the receipts and states that every batch must repeat."""

    def __init__(self, folder, name):
        self.name = name
        self.data = (folder / f"{name}.jsonl").read_bytes()
        rows = [parse(line) for line in self.data.splitlines()]
        check(rows, f"{name} is empty")
        self.ids = [r["id"] for r in rows]
        check(all(isinstance(i, str) for i in self.ids) and len(set(self.ids)) == len(rows), f"{name} needs unique string ids")
        for i, r in enumerate(rows):
            tx, where = r["tx"], f"{name} line {i + 1}"
            check(r["fork"] == "Osaka" and r["env"] == rows[0]["env"], f"{where}: fork or environment differs")
            check(quantity(r["env"]["currentBaseFee"]) == 7, f"{where}: base fee is not 7")
            check(bool(r["pre"]) == (i == 0), f"{where}: only the first line has a starting state")
            check(type(tx["type"]) is int and tx["type"] == 0 and tx["accessList"] == [], f"{where}: not a plain type 0 transaction")
            check(quantity(tx["maxFeePerGas"]) == quantity(tx["maxPriorityFeePerGas"]) == 9, f"{where}: gas price is not 9")
            octets(tx["to"], 20)
        self.want, self.seen = None, set()

    def verify(self, lines):
        check(len(lines) == len(self.ids), f"{self.name}: {len(lines)} replies to {len(self.ids)} transactions")
        text = hashlib.sha256(b"\n".join(lines)).digest()
        if text in self.seen:  # these exact bytes have passed the comparison below
            return
        got = [receipt(parse(line)) for line in lines]
        check([g["id"] for g in got] == self.ids, f"{self.name}: reply ids differ from the input")
        if self.want is None:
            self.want = got
        for g, w in zip(got, self.want):
            for field in w:
                check(g[field] == w[field], f"{w['id']}: {field} differs from the first reference pass")
        self.seen.add(text)

    @property
    def gas(self):
        return [w["gasUsed"] for w in self.want]


def batch(exe, case, count, limit):
    """N timed sequences in a new process. Returns the adapter's own time, the whole process time and the reply lines."""
    start = time.monotonic_ns()
    r = subprocess.run([str(exe), str(count)], input=case.data, capture_output=True, timeout=limit)
    wall = time.monotonic_ns() - start
    check(r.returncode == 0, f"{exe} exit {r.returncode} {r.stderr[-400:].decode(errors='replace')}")
    lines = r.stdout.splitlines()
    check(lines, f"{exe} printed nothing")
    case.verify(lines[:-1])
    t = parse(lines[-1])
    check(set(t) == {"elapsedNs", "iterations", "gasUsed"} and all(type(v) is int for v in t.values()), f"Bad timing line {t}")
    check(t["iterations"] == count, f"{case.name}: {t['iterations']} iterations instead of {count}")
    check(t["gasUsed"] == sum(case.gas), f"{case.name}: gasUsed total differs")
    check(0 < t["elapsedNs"] <= wall, f"{case.name}: elapsedNs {t['elapsedNs']} does not fit in the process time {wall}")
    return t["elapsedNs"], wall, lines[:-1]


def judge(folder, case, lines):
    r = subprocess.run([sys.executable, "-B", str(CHECKER), str(folder), case.name], input=b"\n".join(lines) + b"\n",
                       capture_output=True, timeout=120)
    return r.returncode, (r.stderr or r.stdout)[-400:].decode(errors="replace").strip()


def preflight(exes, folder, cases):
    for case in cases:
        for side, exe in exes.items():
            lines = batch(exe, case, 1, 120)[2]
            code, said = judge(folder, case, lines)
            check(code == 0, f"{case.name}: the checker refused {SIDES[side]}. {said}")
        last = parse(lines[-1])
        spoiled = json.dumps({**last, "gasUsed": last["gasUsed"] + 1}).encode()
        check(judge(folder, case, lines[:-1] + [spoiled])[0] != 0, f"{case.name}: the checker accepted one gas unit too many")
        say("preflight", f"{case.name} {len(case.ids)} tx, {sum(case.gas)} gas, equal and checked")


def limit_for(wall, count, following):
    """Seconds allowed for `following` sequences, from the process time of `count`."""
    return 60 + 4 * wall * following / count / 1e9


def pilot(exe, case, record):
    """Grow one engine's batch until it lasts PILOT_NS. Returns ns for one sequence, and the last process time and count."""
    count, limit = 1, 120
    for _ in range(PILOTS):
        ns, wall, _ = batch(exe, case, count, limit)
        record.append([count, ns])
        if ns >= PILOT_NS:
            return ns / count, wall, count
        following = count * min(100, max(2, math.ceil(2 * PILOT_NS / ns)))
        limit = limit_for(wall, count, following)
        count = following
    raise ValueError(f"{case.name}: {PILOTS} pilots did not reach {PILOT_NS} ns")


def interval(ratios):
    r = random.Random(SEED)
    draws = sorted(statistics.median(r.choices(ratios, k=len(ratios))) for _ in range(RESAMPLES))
    return [draws[124], draws[4874]]


def summary(rows, count, gas):
    ratios = [a / b for a, b in rows]
    medians = [statistics.median(x) for x in zip(*rows)]
    half = len(rows) // 2
    return {"ratio": round(statistics.median(ratios), 5), "ci95": [round(x, 5) for x in interval(ratios)],
            "halves": [round(statistics.median(x), 5) for x in (ratios[:half], ratios[half:])],
            "medianNs": medians, "nsPerSequence": [round(m / count, 1) for m in medians],
            "gasPerSecond": [round(gas * count * 1e9 / m) for m in medians], "shortestNs": min(map(min, rows))}


def stage(name, exes, cases, counts, limits, found, save):
    """36 alternating pairs for every workload. `found` holds each time as soon as it is known."""
    for case in cases:
        found[case.name] = {"pairs": []}
    for i in range(PAIRS):
        for case in cases:
            row = [None, None]
            found[case.name]["pairs"].append(row)
            for side in ("AB" if i % 2 == 0 else "BA"):
                row["AB".index(side)] = batch(exes[side], case, counts[case.name], limits[case.name][exes[side]])[0]
            if (i + 1) % 12 == 0:
                a, b = (statistics.median(x) / 1e6 for x in zip(*found[case.name]["pairs"]))
                say(name, f"{case.name} {i + 1}/{PAIRS} pairs, median batch {a:.1f} and {b:.1f} ms")
        save()
    for case in cases:
        rows = found[case.name]["pairs"]
        found[case.name] = {**summary(rows, counts[case.name], sum(case.gas)), "pairs": rows}
        x = found[case.name]
        say(name, f"{case.name} ratio {x['ratio']:.3f}, 95% {x['ci95'][0]:.3f} to {x['ci95'][1]:.3f}, "
                  f"shortest batch {x['shortestNs'] / 1e6:.1f} ms")
    save()


def run_once(exes, cases, core, one, save):
    """Pilot, control, then the comparison. Returns the status. Only `control-failed` may be repeated."""
    before, start = ticks(), time.monotonic()
    try:
        limits, seconds = {}, 0
        for case in cases:
            record = one["pilots"][case.name] = {"A": [], "B": []}
            sized = {side: pilot(exe, case, record[side]) for side, exe in exes.items()}
            count = one["iterations"][case.name] = math.ceil(TARGET_NS / min(s[0] for s in sized.values()))
            limits[case.name] = {exes[side]: limit_for(wall, n, count) for side, (_, wall, n) in sized.items()}
            a, b = (wall * count / n / 1e9 for _, wall, n in sized.values())
            seconds += PAIRS * (a + 3 * b)
            say("pilot", f"{case.name} N={count}, one sequence {sized['A'][0] / 1e3:.1f} us BEVM and {sized['B'][0] / 1e3:.1f} us REVM")
        save()
        say("plan", f"about {seconds / 60:.1f} minutes for control and comparison")
        control = one["control"] = {}
        stage("control", {"A": exes["B"], "B": exes["B"]}, cases, one["iterations"], limits, control, save)
        bad = [k for k, x in control.items()
               if x["ci95"][0] < BAND[0] or x["ci95"][1] > BAND[1] or x["shortestNs"] < FLOOR_NS]
        if bad:
            say("control", f"failed for {', '.join(bad)}")
            return "control-failed"
        both = one["comparison"] = {}
        stage("comparison", exes, cases, one["iterations"], limits, both, save)
        return "inconclusive" if any(x["shortestNs"] < FLOOR_NS for x in both.values()) else "valid"
    finally:
        after = ticks()
        one["seconds"] = round(time.monotonic() - start, 1)
        one["busy"] = load(before, after, core)
        one["stealTicks"] = after[core][2] - before[core][2]


def ticks():
    """Busy, total and stolen ticks for each CPU."""
    rows = [x.split() for x in Path("/proc/stat").read_text().splitlines() if x.startswith("cpu") and x[3] != " "]
    return {r[0]: (sum(map(int, r[1:9])) - int(r[4]) - int(r[5]), sum(map(int, r[1:9])), int(r[8])) for r in rows}


def load(before, after, core):
    """The busy share of our CPU and the mean of the others."""
    share = {k: (after[k][0] - before[k][0]) / max(1, after[k][1] - before[k][1]) for k in after}
    others = [v for k, v in share.items() if k != core]
    return {"cpu": round(share[core], 3), "others": round(sum(others) / max(1, len(others)), 3)}


def quiet(core):
    end = time.monotonic() + 15
    while True:
        before = ticks()
        time.sleep(3)
        found = load(before, ticks(), core)
        if found["cpu"] < 0.15 and found["others"] < 0.25:
            return found
        if time.monotonic() >= end:
            raise Busy(f"Machine is not quiet: {found}")


def machine(core):
    first = lambda path, key: next((x.split(":")[1].strip() for x in Path(path).read_text().splitlines()
                                   if x.startswith(key)), None)
    governor = Path(f"/sys/devices/system/cpu/{core}/cpufreq/scaling_governor")
    return {"cpu": first("/proc/cpuinfo", "model name"), "arch": platform.machine(), "cpus": os.cpu_count(), "core": core,
            "memory": first("/proc/meminfo", "MemTotal"), "kernel": platform.release(), "python": platform.python_version(),
            "governor": governor.read_text().strip() if governor.exists() else None}


def commit():
    """The checkout, or null where there is none. `changed` lists engine or workload files that differ from the commit."""
    def git(*args):
        r = subprocess.run(["git", *args], cwd=HERE, text=True, capture_output=True)
        return r.stdout.rstrip() if r.returncode == 0 else None
    head = git("rev-parse", "HEAD")
    return {"commit": head, "changed": head and git("status", "--porcelain", "--", ":/core", ":/adapters", ".").splitlines()}


def measure(exes, folder, cases, out, core):
    files = {"bevm": exes["A"], "revm": exes["B"], "run.py": Path(__file__), "RULE.md": HERE / "RULE.md", "check.py": CHECKER,
             **{p.name: p for p in CHECKER.parent.glob("gas.json")},
             **{f"{c.name}.jsonl": folder / f"{c.name}.jsonl" for c in cases}}
    result = {"status": "running", "primary": PRIMARY, "meaning": MEANING, **commit(), "machine": machine(core),
              "hashes": {k: digest(p) for k, p in files.items()}, "gas": {c.name: c.gas for c in cases}, "runs": []}
    out.mkdir(parents=True)

    def save():
        part = out / "result.part"
        part.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
        os.replace(part, out / "result.json")

    try:
        status = "control-failed"
        while status == "control-failed" and len(result["runs"]) < 2:
            idle = quiet(core)
            result["runs"].append({"quietBefore": idle, "iterations": {}, "pilots": {}})
            say("run", f"{len(result['runs'])} of at most 2, {core}")
            status = run_once(exes, cases, core, result["runs"][-1], save)
        check(result["hashes"] == {k: digest(p) for k, p in files.items()}, "A binary, input or script changed during the run")
        result["status"] = "inconclusive" if status == "control-failed" else status
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        result["error"] = str(error)[-600:]
        result["status"] = "invalid" if not isinstance(error, Busy) else "inconclusive" if result["runs"] else "not-started"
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
        cases = [Workload(folder, name) for name in CASES]
        if not args.check_only:
            cores = os.sched_getaffinity(0)
            check(len(cores) == 1, "Pin one CPU with taskset -c")
            check(not args.results.exists(), f"{args.results} exists")
        preflight(exes, folder, cases)
        if args.check_only:
            say("ready", "both engines did the same checked work. Nothing was timed")
            return 0
        return measure(exes, folder, cases, args.results.resolve(), f"cpu{min(cores)}")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as error:
        say("refused", str(error)[-600:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
