#!/usr/bin/env python3
"""Check the results of the standalone tests and print their summary as JSON. Only standalone.sh calls this.

Usage: standalone_check.py DIR S COMMIT SECONDS, where S has the frozen corpora
It counts the corpus rows itself, so a runner that skipped a case or changed a total cannot look like a pass.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CORPORA = {"osaka": ("corpus29", "full"), "amsterdam": ("amsterdam", "amsterdam")}  # The folder in S and the name of the results.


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


def corpus(out, name, manifest, pins):
    """Every reason why the scored rows are not a pass of the whole pinned corpus."""
    problems = []

    def need(ok, message):
        if not ok:
            problems.append(message)

    want, got, summary = rows(manifest), rows(out / f"{name}.jsonl"), json.loads((out / f"{name}.json").read_text())
    totals = {kind: pins["totals"][kind] for kind in ("accepted", "invalid")}
    cases = sum(totals.values())
    expect = {kind: {"pass": count} for kind, count in totals.items()}
    need(digest(manifest) == pins["sha256"]["manifest.jsonl"], "the manifest is not the pinned one")
    need(Counter(r["expect"] for r in want) == totals, "the manifest has other totals")
    need(len(got) == cases, f"{len(got)} rows instead of {cases}")
    need(sorted((r["caseId"], r["key"]) for r in got) == sorted((r["caseId"], r["key"]) for r in want), "the rows are of other cases")
    bad = [r for r in got if set(r) != {"key", "caseId", "status"} or r["status"] != "pass"]
    need(not bad, f"{len(bad)} cases did not pass, first {bad[:1]}")
    need(summary.get("manifestCases") == summary.get("selected") == cases, "the summary covers other cases")
    need(summary.get("status") == {"pass": cases} and summary.get("expect") == expect, "the summary has other outcomes")
    need(summary.get("class") == {} and summary.get("faults") == [] and summary.get("unreproducedFaults") == 0, "the run had faults")
    need(summary.get("sha256") == {**{k.split(".")[0]: v for k, v in pins["sha256"].items()}, "results": digest(out / f"{name}.jsonl")},
         "the summary names other files")
    return problems


def main():
    out, prepared, commit, seconds = Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:]
    pins = {fork: json.loads((ROOT / f"evidence/{fork}-corpus/summary.json").read_text()) for fork in CORPORA}
    try:
        problems = [f"{fork}: {p}" for fork, (folder, name) in CORPORA.items()
                    for p in corpus(out / "tests", name, prepared / folder / "manifest.jsonl", pins[fork])]
        tests = {log.stem.removeprefix("test-"): passed(log.read_text()) for log in sorted((out / "logs").glob("test-*.log"))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problems = [f"unreadable: {error!r}"]
    if problems:
        sys.exit("\n".join(f"REFUSED {p}" for p in problems))
    binary = out / "bevm-signed"
    dynamic = subprocess.run(["readelf", "-d", binary], check=True, capture_output=True, text=True).stdout
    print(json.dumps({
        "commit": commit,
        "trees": {path: subprocess.run(["git", "rev-parse", f"{commit}:{path}"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
                  for path in ("core", "standalone")},
        "binary": {"sha256": digest(binary), "bytes": binary.stat().st_size, "sharedLibraries": re.findall(r"\(NEEDED\).*\[(.+)\]", dynamic)},
        "corpora": {fork: {**{kind: pins[fork]["totals"][kind] for kind in ("accepted", "invalid")}, "results": digest(out / f"tests/{name}.jsonl")}
                    for fork, (_, name) in CORPORA.items()},
        "tests": tests,
        "seconds": int(seconds),
    }, indent=1))


if __name__ == "__main__":
    main()
