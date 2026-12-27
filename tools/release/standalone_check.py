#!/usr/bin/env python3
"""Name the corpora of the standalone program, check its results and those of the block tests, and print their summary as JSON.

Usage: standalone_check.py                         list the corpora: name, folder in S, record of its digests and totals
       standalone_check.py RESULTS S               check the results that standalone/tests/run.sh has scored
       standalone_check.py DIR S COMMIT SECONDS    the same for a whole run of standalone.sh, then print its summary
S has the frozen corpora. It counts the rows itself, so a runner that skipped a case or changed a total cannot look like a
pass. A case may be unsupported only if standalone/tests/unsupported.json names it, and then it must be. In the same way
adapters/block/known.json holds every block test that may fail, with exactly what must be reported for it.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
OLDER = ("prague", "cancun", "shanghai", "paris", "london", "berlin", "istanbul", "constantinoplefix", "byzantium", "spuriousdragon",
         "tangerinewhistle", "homestead", "frontier")
# The runner starts them in this order. The longest come first, so that none is left to run alone at the end.
CORPORA = {"amsterdam": ("amsterdam", "evidence/amsterdam-corpus/summary.json"), "osaka": ("corpus29", "evidence/osaka-corpus/summary.json"),
           **{fork: (f"older/{fork}", f"evidence/older-forks-corpus/{fork}.json") for fork in OLDER}}
UNSUPPORTED = json.loads((ROOT / "standalone/tests/unsupported.json").read_text())
BLOCKS, KNOWN = ROOT / "evidence/block-corpus/summary.json", ROOT / "adapters/block/known.json"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def passed(log):
    """The count on the last line of a test log."""
    last = (log.splitlines() or [""])[-1]
    match = re.fullmatch(r"ok ([1-9][0-9]*) passed", last)
    if not match:
        raise ValueError(f"the log does not end with a count of passed tests: {last!r}")
    return int(match[1])


def corpus(out, name, manifest, pins, unsupported=None):
    """Every reason why the scored rows are not a pass of the whole pinned corpus, but for the one case named as unsupported."""
    problems = []

    def need(ok, message):
        if not ok:
            problems.append(message)

    want, got, summary = rows(manifest), rows(out / f"{name}.jsonl"), json.loads((out / f"{name}.json").read_text())
    totals = {kind: pins["totals"][kind] for kind in ("accepted", "invalid")}
    cases = sum(totals.values())
    status = {r["caseId"]: "unsupported" if r["caseId"] == unsupported else "pass" for r in want}
    expect = {kind: Counter(status[r["caseId"]] for r in want if r["expect"] == kind) for kind in totals}
    detail = {"pass": {}, "unsupported": {"class": "unsupported", "actual": UNSUPPORTED["actual"], "expected": None}}
    need(digest(manifest) == pins["sha256"]["manifest.jsonl"], "the manifest is not the pinned one")
    need(Counter(r["expect"] for r in want) == totals, "the manifest has other totals")
    need(len(got) == cases, f"{len(got)} rows instead of {cases}")
    need(sorted((r["caseId"], r["key"]) for r in got) == sorted((r["caseId"], r["key"]) for r in want), "the rows are of other cases")
    named = [r["caseId"] for r in want if r.get("id", "").startswith(UNSUPPORTED["test"] + "[")]
    need(named == [unsupported] if unsupported else not named, f"{unsupported} is not the case of the test in unsupported.json, {named}")
    bad = [r for r in got if r["caseId"] in status and
           r != {"key": r["key"], "caseId": r["caseId"], "status": status[r["caseId"]], **detail[status[r["caseId"]]]}]
    need(not bad, f"{len(bad)} cases have another result than expected, first {bad[:1]}")
    need(summary.get("manifestCases") == summary.get("selected") == cases, "the summary covers other cases")
    need(summary.get("status") == Counter(status.values()) and summary.get("expect") == expect, "the summary has other outcomes")
    need(summary.get("class") == ({"unsupported": 1} if unsupported else {}), "the summary has other failure classes")
    need(summary.get("faults") == [] and summary.get("unreproducedFaults") == 0, "the run had faults")
    need(summary.get("sha256") == {**{k.split(".")[0]: v for k, v in pins["sha256"].items()}, "results": digest(out / f"{name}.jsonl")},
         "the summary names other files")
    return problems


def blocks(results):
    """Every reason why a report of adapters/block/score.py is not the whole pinned corpus with exactly the known failures."""
    got, pins, known = (json.loads(path.read_text()) for path in (results, BLOCKS, KNOWN))
    known, tests = known["failures"], pins["tests"]
    fails = Counter(r["network"] for r in known)

    def status(count, failed):
        return {k: n for k, n in (("pass", count - failed), ("fail", failed)) if n}
    want = {"pinsSha256": digest(BLOCKS), "pinnedTests": tests, "selected": {"tests": tests, "blocks": pins["blocks"]},
            "status": status(tests, len(known)), "class": dict(Counter(r["class"] for r in known)),
            "networks": {n: status(p["tests"], fails[n]) for n, p in pins["networks"].items()}, "faults": []}
    return [f"not a known failure: {r}" for r in got["failures"] if r not in known][:20] + \
        [f"known.json has this failure, but it is gone or changed: {r}" for r in known if r not in got["failures"]] + \
        [f"{key} is {got[key]} instead of {value}" for key, value in want.items() if got[key] != value]


def main():
    if len(sys.argv) == 1:
        for name, (folder, record) in CORPORA.items():
            print(name, folder, record)
        return
    out, prepared, *run = Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:]
    results, known = out / "tests" if run else out, UNSUPPORTED["cases"]
    pins = {fork: json.loads((ROOT / record).read_text()) for fork, (_, record) in CORPORA.items()}
    problems, tests = [], {}
    for fork, (folder, _) in CORPORA.items():
        try:
            problems += [f"{fork}: {p}" for p in corpus(results, fork, prepared / folder / "manifest.jsonl", pins[fork], known.get(fork))]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            problems.append(f"{fork}: unreadable: {error!r}")
    for log in sorted((out / "logs").glob("test-*.log")) if run else ():
        try:
            tests[log.stem.removeprefix("test-")] = passed(log.read_text())
        except (OSError, ValueError) as error:
            problems.append(f"{log.name}: {error}")
    if run:
        try:
            problems += [f"blocks: {p}" for p in blocks(results / "blocks.json")]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            problems.append(f"blocks: unreadable: {error!r}")
    if problems:
        sys.exit("\n".join(f"REFUSED {p}" for p in problems))
    if not run:
        for fork, pin in pins.items():
            cases, case = pin["totals"]["variants"], known.get(fork)
            print(f"{fork}: {cases - bool(case)} of {cases} pass" + (f", and {case} is unsupported, see unsupported.json" if case else ""))
        return
    commit, seconds = run
    binary = out / "bevm-signed"
    dynamic = subprocess.run(["readelf", "-d", binary], check=True, capture_output=True, text=True).stdout
    print(json.dumps({
        "commit": commit,
        "trees": {path: subprocess.run(["git", "rev-parse", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
                  for path in ("core", "standalone")},
        "binary": {"sha256": digest(binary), "bytes": binary.stat().st_size, "sharedLibraries": re.findall(r"\(NEEDED\).*\[(.+)\]", dynamic)},
        "corpora": {fork: {**{kind: pin["totals"][kind] for kind in ("accepted", "invalid")}, "unsupported": int(fork in known),
                           "results": digest(results / f"{fork}.jsonl")} for fork, pin in pins.items()},
        "blocks": {**json.loads((results / "blocks.json").read_text())["status"], "failures": [r["id"] for r in json.loads(KNOWN.read_text())["failures"]],
                   "program": digest(out / "bevm-block"), "results": digest(results / "blocks.json")},
        "tests": tests,
        "seconds": int(seconds),
    }, indent=1))


if __name__ == "__main__":
    main()
