"""Decide per case whether a finished A/A and A/B run supports a frame cost screen. Usage: verdict.py AA_DIR AB_DIR

Re-analyses the raw pairs with the kit's own functions. Any noisy, short, missing or divergent run, or a control taken
with another setup, makes every case inconclusive. Exits 0 only when all cases pass. This is never an adoption decision.
"""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("kit_bench", ROOT / "parity/tools/bench.py")
kit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kit)
WANT = {"AA": "noise-ok", "AB": "screen-only"}


def analyse(path, mode):
    """The kit's summary of one run, plus the setup it was taken with."""
    run = json.loads((path / "run.json").read_text())
    rows = [json.loads(line) for line in (path / "raw.jsonl").read_text().splitlines()]
    kit.check(run["mode"] == mode and run["cases"] == kit.TINY, "Wrong mode or cases")
    a, b = run["hashes"]["A"], run["hashes"]["B"]
    kit.check(a and b and (a == b) == (mode == "AA"), "Wrong binary identity for " + mode)
    kit.check(run["pairs"] >= 30, "Fewer than 30 pairs")
    summary = kit.analyse(rows, kit.rows("tiny"), run["pairs"], run["iterations"], mode)
    setup = {k: run[k] for k in ("iterations", "warmup", "environment")}
    return summary["cases"], {**setup, "revm": run["hashes"]["B"]}


def classify(aa, ab):
    reasons, found, setups = [], {}, {}
    for mode, path in (("AA", aa), ("AB", ab)):
        try:
            found[mode], setups[mode] = analyse(Path(path), mode)
        except (OSError, ValueError, KeyError, TypeError) as error:
            reasons.append(f"{mode}: {error}")
            continue
        reasons += [f"{mode} {name} is {case['assessment']}" for name, case in found[mode].items()
                    if case["assessment"] != WANT[mode]]
    if len(setups) == 2:
        reasons += [f"A/A and A/B used different {key}" for key in setups["AA"] if setups["AA"][key] != setups["AB"][key]]
    cases = {}
    for name in kit.TINY:
        case = cases[name] = {"verdict": "inconclusive" if reasons else "screen-only"}
        for mode, summary in found.items():
            case[mode] = {k: summary[name][k] for k in ("medianA_ns", "medianB_ns", "pairedMedianRatio", "bootstrap95")}
        if not reasons:
            case["overhead"] = round(case["AB"]["pairedMedianRatio"] - 1, 4)
    return {"scope": "tiny frame batches on one machine", "reasons": reasons, "cases": cases}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: verdict.py AA_DIR AB_DIR")
    result = classify(*sys.argv[1:])
    print(json.dumps(result, indent=2))
    sys.exit(bool(result["reasons"]))
