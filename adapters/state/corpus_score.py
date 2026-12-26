#!/usr/bin/env python3
"""Score a state engine over a frozen corpus in batches, with the rules of harness.py.

Takes harness.py's switches. A folder from corpus_freeze.py must match its own summary.json and the reviewed
record in --pins, by digest and by count. Fixtures the freeze could not convert are scored as unsupported.
Only the committed #21 sample manifest, named with --manifest, runs without a summary. A batch that crashes, hangs or prints unattributable output is split until
the guilty cases stand alone. Exit 0 when every selected case passes, 1 when any does not or a batch
fault did not recur, 2 when inputs, filters or reference roots are unsound.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import (ROOT, Malformed, Stop, allocation, check_reply, hashes, judge, load, log_list, pairs, parse, require)

SAMPLE = ROOT / "evidence/state-baseline/manifest.jsonl"


def execute(command, rows, timeout):
    """Like harness.execute, but the time limit also covers children that hold the pipe."""
    text = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    try:
        child = subprocess.Popen(shlex.split(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
    except OSError as exc:
        raise Stop(f"Cannot start {command}: {exc}") from None
    try:
        out, _ = child.communicate(text.encode(), timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", f"no result within {timeout} s"
    finally:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        child.stdout.close()
    if child.returncode:
        return "crash", f"exit status {child.returncode}"
    try:
        return "ok", out.decode()
    except UnicodeDecodeError:
        return "unattributable", "invalid UTF-8"


def group(row):
    """fork/eip directory of the fixture, for example prague/eip7623_increase_calldata_cost."""
    parts = re.sub("^state_tests/for_[a-z0-9]+/", "", row.get("json_path", "")).split("/")[:-1]
    return "/".join(parts[:2]) or "ungrouped"


def select(rows, args):
    chosen = set(rows)
    if args.key:
        known = {name for i, r in rows.items() for name in (i, r["key"])}
        require(set(args.key) <= known, f"Unknown case: {sorted(set(args.key) - known)}")
        chosen &= {i for i, r in rows.items() if {i, r["key"]} & set(args.key)}
    if args.group:
        wanted = [g.strip("/") for g in args.group]
        inside = {g: {i for i, r in rows.items() if (group(r) + "/").startswith(g + "/")} for g in wanted}
        require(all(inside.values()), f"Empty group: {[g for g in wanted if not inside[g]]}")
        chosen &= set().union(*inside.values())
    if args.rerun:
        old = [json.loads(line) for line in args.rerun.read_text().splitlines()]
        require({r["caseId"] for r in old} <= set(rows), "Earlier results name unknown cases")
        chosen &= {r["caseId"] for r in old if r["status"] != "pass"}
    require(chosen, "The filters select no case")
    return [i for i in rows if i in chosen]


def check_manifest(rows, oracle):
    variants = {}
    for i, row in rows.items():
        if "expect" in row:
            require(row["expect"] == ("invalid" if oracle[i]["exception"] else "accepted"), f"Manifest expectation differs: {i}")
        if "variants" in row:
            variants.setdefault((row["key"], row["variants"]), []).append(row["variant"])
    for (key, count), found in variants.items():
        require(sorted(found) == list(range(count)), f"Manifest lacks or repeats a variant of {key}")


def bind(args, rows):
    """Check a frozen corpus against its summary and the reviewed pins. Return its unconverted variants by id."""
    path = args.folder / "summary.json"
    require(path.is_file(), f"{path} is missing, so the corpus cannot be shown to be whole")
    summary, pins = (json.loads(p.read_text(), object_pairs_hook=pairs) for p in (path, args.pins))
    for name in ("archive", "totals", "sha256"):
        require(summary[name] == pins[name], f"summary.json {name} differs from {args.pins}")
    files = {"inputs.jsonl": args.folder / "inputs.jsonl", "oracle.jsonl": args.folder / "oracle.jsonl", "manifest.jsonl": args.manifest}
    require(set(summary["sha256"]) == set(files), "summary.json names other files")
    for name, file in files.items():
        require(hashlib.sha256(file.read_bytes()).hexdigest() == summary["sha256"][name], f"{name} differs from summary.json")
    left = summary["unsupported"]
    extra = {f"{r['key']}:{n}": {**r, "variant": n} for r in left for n in range(r["variants"])}
    invalid = sum(r["expect"] == "invalid" for r in rows.values())
    keys = {r["key"] for r in rows.values()}
    every = [*rows.values(), *left]
    counted = {"fixtures": len(keys) + len(left), "files": len({r["json_path"] for r in every}),
               "variants": len(rows) + len(extra), "accepted": len(rows) - invalid, "invalid": invalid,
               "unsupportedFixtures": len(left), "unsupportedVariants": len(extra)}
    require(counted == summary["totals"], f"Corpus counts {counted} differ from summary.json")
    require(len({r["key"] for r in every}) == counted["fixtures"], "An unsupported fixture is repeated or also in the manifest")
    require(sum(r["variants"] for r in left) == len(extra), "An unsupported fixture has no variants")
    return extra


class Scorer:
    def __init__(self, args, inputs, oracle, reasons):
        self.args, self.inputs, self.oracle, self.reasons = args, inputs, oracle, reasons
        self.lock, self.faults, self.isolated = threading.Lock(), [], 0

    def batch(self, ids):
        canonical = [{"id": i, "post": allocation(self.oracle[i]["post"]), "logs": log_list(self.oracle[i]["logs"])} for i in ids]
        for i, pair in hashes(self.args.roots, canonical, self.args.timeout).items():
            require(pair == (self.oracle[i]["stateRoot"], self.oracle[i]["logsHash"]), f"--roots disagrees with EELS on {i}")
        return self.attempt(ids)

    def answers(self, ids):
        state, text = execute(self.args.engine, [self.inputs[i] for i in ids], self.args.timeout)
        if state != "ok":
            return state, text
        try:
            found = parse(text, "engine")
            require(set(found) <= set(ids), "Engine answered for an unknown id")
        except Stop as exc:
            return "unattributable", str(exc)
        return "ok", found

    def attempt(self, ids, nested=False):
        state, found = self.answers(ids)
        if state == "ok":
            return self.score(ids, found)
        status, failure = ("error", state) if state == "unattributable" else (state, "engine-" + state)
        with self.lock:
            split = len(ids) > 1 and self.isolated < self.args.isolate
            if not split:
                self.isolated += len(ids) == 1
        if split:
            half = len(ids) // 2
            results = {**self.attempt(ids[:half], True), **self.attempt(ids[half:], True)}
        else:
            note = found if len(ids) == 1 else f"{found}, whole batch of {len(ids)}, not isolated"
            results = {i: (status, failure, note, None) for i in ids}
        if not nested:
            guilty = [i for i, r in results.items() if r[1] in ("unattributable", "engine-crash", "engine-timeout")]
            with self.lock:
                self.faults.append({"class": failure, "detail": found, "cases": ids, "guilty": guilty})
        return results

    def score(self, ids, answered):
        results, replies = {}, {}
        for i in ids:
            if i not in answered:
                results[i] = "error", "missing", None, None
                continue
            try:
                replies[i] = check_reply(answered[i])
            except Malformed as exc:
                results[i] = "error", "malformed", str(exc), None
        done = [r for r in replies.values() if r["status"] == "accepted"]
        found = hashes(self.args.roots, done, self.args.timeout)
        checked = hashes(self.args.check_roots, done, self.args.timeout) if self.args.check_roots else found
        for i, reply in replies.items():
            results[i] = judge(reply, self.oracle[i], found.get(i), checked.get(i), self.reasons)
        return results


def tally(chosen, rows, results, name):
    out = {}
    for i in chosen:
        out.setdefault(name(rows[i]), Counter())[results[i][0]] += 1
    return dict(sorted(out.items()))


def reason_table(paths):
    table = {}
    for path in paths:
        for pattern, name in json.loads(path.read_text(), object_pairs_hook=pairs).items():
            require(table.setdefault(pattern, name) == name, f"Reason tables disagree on {pattern}")
    return table


def run(args):
    require(min(args.batch, args.jobs) > 0 and args.timeout > 0 and args.isolate >= 0, "Limits must be positive")
    for path in (args.out, args.summary):
        require(path is None or not path.exists(), f"{path} exists")
    args.manifest = args.manifest or args.folder / "manifest.jsonl"
    rows, inputs, oracle = load(args.folder, args.manifest)
    check_manifest(rows, oracle)
    extra = {} if args.manifest.resolve() == SAMPLE.resolve() else bind(args, rows)
    rows |= extra
    chosen = select(rows, args)
    scorer = Scorer(args, inputs, oracle, reason_table(args.reasons))
    results = {i: ("unsupported", "unsupported-fixture", extra[i]["reason"], None) for i in chosen if i in extra}
    runnable = [i for i in chosen if i in inputs]
    with ThreadPoolExecutor(args.jobs) as pool:
        try:
            for part in pool.map(scorer.batch, [runnable[n:n + args.batch] for n in range(0, len(runnable), args.batch)]):
                results.update(part)
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    require(set(results) == set(chosen), "Lost a case")
    with args.out.open("x") as out:
        for i in chosen:
            status, failure, actual, expected = results[i]
            record = {"key": rows[i]["key"], "caseId": i, "status": status}
            if status != "pass":
                record.update({"class": failure, "actual": actual, "expected": expected})
            out.write(json.dumps(record) + "\n")
    status = Counter(results[i][0] for i in chosen)
    loose = [f for f in scorer.faults if not f["guilty"]]
    if args.summary:
        files = {n: args.folder / f"{n}.jsonl" for n in ("inputs", "oracle")} | {"manifest": args.manifest, "results": args.out}
        files |= {f"reasons{n}": path for n, path in enumerate(args.reasons)}
        report = {"manifestCases": len(rows), "selected": len(chosen), "status": status,
                  "class": Counter(r[1] for r in results.values() if r[0] != "pass"),
                  "expect": tally(chosen, rows, results, lambda r: r.get("expect", "unstated")),
                  "groups": tally(chosen, rows, results, group),
                  "faults": scorer.faults, "unreproducedFaults": len(loose),
                  "engine": args.engine, "roots": args.roots, "checkRoots": args.check_roots,
                  "sha256": {n: hashlib.sha256(path.read_bytes()).hexdigest() for n, path in files.items()}}
        with args.summary.open("x") as out:
            json.dump(report, out, indent=1)
            out.write("\n")
    print(f"{status['pass']}/{len(chosen)} pass, {len(chosen)} of {len(rows)} manifest cases selected")
    for i in chosen:
        if results[i][0] != "pass":
            print(*results[i][:2], rows[i].get("id", i))
    for fault in loose:
        print(f"{fault['class']} did not recur after splitting the batch at {fault['cases'][0]}: {fault['detail']}")
    return 0 if status["pass"] == len(chosen) and not loose else 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path, help="Directory with inputs.jsonl and oracle.jsonl")
    p.add_argument("--manifest", type=Path, help="Default: manifest.jsonl in the folder. Name the #21 sample manifest to score the sample")
    p.add_argument("--pins", type=Path, default=ROOT / "evidence/osaka-corpus/summary.json", help="Reviewed corpus digests and totals")
    p.add_argument("--engine", required=True, help="Command that reads cases and writes replies")
    p.add_argument("--roots", required=True, help="Reference root command, checked against EELS first")
    p.add_argument("--check-roots", help="Second root command, for example the Blood one")
    p.add_argument("--reasons", type=Path, action="append", default=[], help="Reason table as in harness.py. Repeat to merge")
    p.add_argument("--timeout", type=float, default=60, help="Seconds for each process, thus for each batch")
    p.add_argument("--out", type=Path, required=True, help="New results file")
    p.add_argument("--summary", type=Path, help="New JSON file with totals, groups, batch faults and hashes")
    p.add_argument("--batch", type=int, default=64, help="Cases per engine process")
    p.add_argument("--jobs", type=int, default=4, help="Batches at a time")
    p.add_argument("--isolate", type=int, default=20, help="Stop splitting bad batches after this many isolated cases")
    p.add_argument("--key", action="append", help="Only this manifest key or caseId. Repeatable")
    p.add_argument("--group", action="append", help="Only this fixture directory, such as prague or prague/eip7702_set_code_tx. Repeatable")
    p.add_argument("--rerun", type=Path, help="Only cases that did not pass in this earlier results file")
    return run(p.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
