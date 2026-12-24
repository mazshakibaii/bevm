#!/usr/bin/env python3
"""Paired Osaka frame cost screen. Adapters time their own in-process loops."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PINS = json.loads((DATA / "baselines.json").read_text())
TINY = ["exact-42", "short-42", "revert-42"]
WIDE = TINY + ["add-wrap", "clz-one", "msize-rounding", "jump-into-push", "stack-limit"]
FIELDS = ("cpu", "os", "affinity", "governor", "compilerFlags", "rustc", "bloodBuild",
          "allocator", "revmFeatures", "bevmCommit", "adapterCommits", "buildLog", "reviewer")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def meta(path):
    m = json.loads(path.read_text())
    for k in FIELDS:
        check(isinstance(m.get(k), str) and m[k].strip() and "<" not in m[k], f"Fill {k}")
    for k in ("blood", "revm"):
        check(m.get(k + "Commit") == PINS[k]["commit"], f"Baseline mismatch for {k}")
    return m


def rows(profile):
    casebook = {c["id"]: c for c in map(json.loads, (DATA / "smoke.jsonl").read_text().splitlines())}
    return [casebook[k] for k in (TINY if profile == "tiny" else WIDE)]


def request(case, count, warmup):
    return {**{k: case[k] for k in ("id", "fork", "code", "gas")},
            "iterations": count, "warmup": warmup}


def validate(response, case, count):
    check(isinstance(response, dict), "Response object required")
    for k, want in {"id": case["id"], "iterations": count, **case["expected"]}.items():
        x = response.get(k)
        check(type(x) is type(want) and x == want, f"{case['id']} mismatch in {k}")
    for k in ("elapsedNs",):
        check(type(response.get(k)) is int and response[k] > 0, f"Invalid {k}")
    check(response.get("consistent") is True, "Inconsistent batch")
    return response["elapsedNs"] / count


def sample(exe, packet):
    result = subprocess.run([str(exe)], input=json.dumps(packet) + "\n",
                            text=True, capture_output=True, timeout=120)
    check(result.returncode == 0, f"{exe} exit {result.returncode} {result.stderr[-600:]}")
    return json.loads(result.stdout)


def interval(ratios):
    r = random.Random(20261223)
    draws = sorted(statistics.median(r.choices(ratios, k=len(ratios))) for _ in range(5000))
    return [draws[124], draws[4874]]


def analyse(samples, cases, pairs, count, mode):
    check(len(samples) == pairs * len(cases), "Missing or extra pairs")
    summary = {"mode": mode, "scope": "frame batches only", "cases": {}}
    for j, case in enumerate(cases):
        a, b, ratios = [], [], []
        short = False
        for i in range(pairs):
            row = samples[i * len(cases) + j]
            order = "AB" if (i + j) % 2 == 0 else "BA"
            check((row["pair"], row["case"], row["order"]) == (i, case["id"], order),
                  "Wrong pair, case or order")
            x, y = [validate(row[side], case, count) for side in "AB"]
            short |= min(row[side]["elapsedNs"] for side in "AB") < 50_000_000
            a.append(x)
            b.append(y)
            ratios.append(x / y)
        lo, hi = interval(ratios)
        state = "screen-only"
        if pairs < 30 or short:
            state = "recalibrate"
        elif mode == "AA":
            state = "noise-ok" if lo >= 0.95 and hi <= 1.05 else "noisy"
        summary["cases"][case["id"]] = dict(pairs=pairs, medianA_ns=statistics.median(a),
            medianB_ns=statistics.median(b), pairedMedianRatio=statistics.median(ratios),
            bootstrap95=[lo, hi], assessment=state)
    return summary


def write_json(path, obj):
    with path.open("x") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def run(args):
    check(2 <= args.pairs <= 1000 and args.pairs % 2 == 0, "Use an even 2–1000 pairs")
    check(args.iterations > 0 and args.warmup > 0, "Positive counts required")
    m = meta(args.meta)
    a = (args.revm if args.aa else args.bevm)
    check(a is not None, "--bevm is required for A/B")
    exes = {"A": a.resolve(strict=True), "B": args.revm.resolve(strict=True)}
    hashes = {k: digest(v) for k,v in exes.items()}
    check(args.aa or hashes["A"] != hashes["B"], "Use --aa for the same executable")
    cases = rows(args.profile)
    mode = "AA" if args.aa else "AB"
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "run.json", dict(environment=m, pins=PINS, mode=mode, cases=[c["id"] for c in cases],
        hashes=hashes, vectors=digest(DATA / "smoke.jsonl"), harness=digest(Path(__file__)),
        pairs=args.pairs, iterations=args.iterations, warmup=args.warmup))
    samples = []
    with (out / "raw.jsonl").open("x") as log:
        for i in range(args.pairs):
            for j, case in enumerate(cases):
                packet = request(case, args.iterations, args.warmup)
                row = dict(pair=i, case=case["id"], order="AB" if (i+j)%2 == 0 else "BA")
                try:
                    for side in row["order"]:
                        row[side] = sample(exes[side], packet)
                        validate(row[side], case, args.iterations)
                finally:
                    log.write(json.dumps(row)+"\n")
                    log.flush()
                samples.append(row)
    check(hashes == {k: digest(v) for k,v in exes.items()}, "Binary changed during run")
    report = analyse(samples, cases, args.pairs, args.iterations, mode)
    report["rawSHA256"] = digest(out / "raw.jsonl")
    write_json(out / "summary.json", report)
    print(json.dumps(report, indent=2))
    return int(any(v["assessment"] in ("noisy","recalibrate") for v in report["cases"].values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["revm", "bevm", "meta", "out"]:
        parser.add_argument("--"+arg, type=Path, required=arg!="bevm")
    parser.add_argument("--aa", action="store_true", help="REVM vs itself")
    parser.add_argument("--profile", choices=["tiny","wide"], default="tiny")
    parser.add_argument("--pairs", type=int, default=30)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--warmup", type=int, default=10000)
    return run(parser.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit("No valid comparison. "+str(error))
