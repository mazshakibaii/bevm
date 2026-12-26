#!/usr/bin/env python3
"""Score a block engine on the tests that freeze.py froze. README.md has the engine's protocol and the scoring rules.

Each file it reads must match the reviewed record in --pins by SHA-256 and count. The tests are split into batches, and --jobs
engine processes run at a time. A batch that crashes, hangs or prints unattributable output is split until the guilty tests
stand alone. Exit 0 when every selected test passes, 1 when any does not or a batch fault did not recur, 2 when the run can't
be scored.
"""
import argparse
from collections import Counter
from concurrent.futures import BrokenExecutor, ProcessPoolExecutor
import hashlib
import json
import multiprocessing
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "adapters/state"), str(ROOT / "adapters/block")]
import corpus_score
from freeze import FILES, case_id
from harness import Malformed, Stop, allocation, data, fields, pairs, require, well

STATUS = {"accepted": (), "invalid": ("name",), "unsupported": ("reason",)}
# A few tests have a block of 8 MB, which is 16 MB of text.
BATCH_BYTES = 32 << 20


def check_reply(reply, count):
    """Return the blocks, the last hash and the state in one spelling. Both are None after an unsupported block."""
    blocks = reply.get("blocks")
    well(isinstance(blocks, list) and len(blocks) == count, f"blocks is not a list of {count}")
    for block in blocks:
        status = block.get("status") if isinstance(block, dict) else None
        well(isinstance(status, str) and status in STATUS, "unknown status")
        fields(block, ("status", *STATUS[status]), "block")
        well(all(isinstance(block[k], str) and block[k].strip() for k in STATUS[status]), "name or reason is empty")
    if any(b["status"] == "unsupported" for b in blocks):
        well(set(reply) <= {"id", "blocks", "head", "post"}, "reply fields")
        return blocks, None, None
    fields(reply, ("id", "blocks", "head", "post"), "reply")
    return blocks, data(reply["head"], "head", 32), allocation(reply["post"])


def difference(got, want):
    """The first account that differs, on both sides, with only the fields and slots that differ."""
    def rest(one, other):
        out = {k: v for k, v in one.items() if v != other[k]}
        if "storage" in out:
            out["storage"] = {k: v for k, v in one["storage"].items() if other["storage"].get(k) != v}
        return out
    address = min(a for a in got.keys() | want.keys() if got.get(a) != want.get(a))
    one, other = got.get(address), want.get(address)
    return ({address: rest(one, other)}, {address: rest(other, one)}) if one and other else ({address: one}, {address: other})


def judge(reply, want):
    """Return status, class, and what was found and expected. The first block with a wrong answer decides, but a wrong reason only
    if nothing else is wrong."""
    blocks, head, post = check_reply(reply, len(want["blocks"]))
    reason = None
    for number, (block, allowed) in enumerate(zip(blocks, want["blocks"])):
        found = {"block": number, **block}
        if block["status"] == "unsupported":
            return reason or ("unsupported", "unsupported", found, None)
        if block["status"] == "accepted" and allowed is not None:
            return "fail", "accepted-invalid", found, allowed
        if block["status"] == "invalid" and allowed is None:
            return "fail", "rejected-valid", found, "accepted"
        if block["status"] == "invalid" and block["name"] not in allowed:
            reason = reason or ("fail", "wrong-exception", found, allowed)
    if head != want["head"]:
        return "fail", "head", head, want["head"]
    expected = allocation(want["post"])
    if post != expected:
        return "fail", "post", *difference(post, expected)
    return reason or ("pass", None, None, None)


class Batch(corpus_score.Scorer):
    """The splitting of corpus_score.py, with the rules for blocks."""
    # Every process counts isolated tests in the same place, so that --isolate limits the whole run.
    isolated = property(lambda self: ISOLATED.value, lambda self, count: setattr(ISOLATED, "value", count))

    def __init__(self, args, inputs, answers):
        self.args, self.inputs, self.oracle, self.lock, self.faults = args, inputs, answers, ISOLATED.get_lock(), []

    def score(self, ids, answered):
        results = {}
        for i in ids:
            try:
                results[i] = judge(answered[i], self.oracle[i]) if i in answered else ("error", "missing", None, None)
            except Malformed as exc:
                results[i] = "error", "malformed", str(exc), None
        return results


def share(isolated):
    global ISOLATED
    ISOLATED = isolated


def score(args, tests):
    """Run one batch in a process of its own. Return a record for each test, and the batch's faults."""
    rows = [{}, {}]
    for number, network, *places in tests:
        for found, name, (at, size) in zip(rows, FILES, places):
            with (args.folder / network / name).open("rb") as f:
                f.seek(at)
                found[number] = json.loads(f.read(size))
    batch = Batch(args, *rows)
    results = batch.attempt([t[0] for t in tests])
    out = []
    for number, network, *_ in tests:
        status, failure, actual, expected = results[number]
        want = rows[1][number]
        out.append((len(want["blocks"]), {"id": number, "network": network, "test": want["test"], "status": status,
                                          "class": failure, "actual": actual, "expected": expected}))
    return out, batch.faults


def scan(path, digest):
    """Check a file's SHA-256 and return where the line of each test is, by id."""
    places, at, state = [], 0, hashlib.sha256()
    with path.open("rb") as f:
        for line in f:
            state.update(line)
            places.append((line[7:23], (at, len(line))))  # after {"id":"
            at += len(line)
    require(state.hexdigest() == digest, f"{path} differs from the reviewed corpus")
    return {number.decode(): place for number, place in places}


def select(args):
    """Return id, network, and the place in both files of each chosen test, with the number of pinned tests."""
    pins = json.loads(args.pins.read_text(), object_pairs_hook=pairs)["networks"]
    networks = [n for n in pins if not args.network or n in args.network]
    require(set(args.network or ()) <= set(networks), f"Unknown network: {sorted(set(args.network or ()) - set(networks))}")
    tests = []
    for network in networks:
        inputs, answers = (scan(args.folder / network / name, pins[network]["sha256"][name]) for name in FILES)
        require(list(inputs) == list(answers) and len(inputs) == pins[network]["tests"], f"{network} has other tests than {args.pins}")
        tests += [(i, network, place, answers[i]) for i, place in inputs.items()]
    if args.id:
        wanted = {i if re.fullmatch("[0-9a-f]{16}", i) else case_id(i) for i in args.id}
        tests = [t for t in tests if t[0] in wanted]
        require(len(tests) == len(wanted), "An id is unknown in the selected networks")
    return tests, sum(p["tests"] for p in pins.values())


def batches(tests, count):
    part, size = [], 0
    for test in tests:
        part.append(test)
        size += test[2][1]
        if len(part) == count or size >= BATCH_BYTES:
            yield part
            part, size = [], 0
    if part:
        yield part


def run(args):
    require(min(args.batch, args.jobs) > 0 and args.timeout > 0 and args.isolate >= 0, "Limits must be positive")
    require(not args.out.exists(), f"{args.out} exists")
    tests, pinned = select(args)
    parts = list(batches(tests, args.batch))
    blocks, networks, classes, failures, faults = 0, {}, Counter(), [], []
    with ProcessPoolExecutor(args.jobs, initializer=share, initargs=(multiprocessing.Value("i"),)) as pool:
        try:
            for rows, found in pool.map(score, [args] * len(parts), parts):
                faults += found
                for count, row in rows:
                    blocks += count
                    networks.setdefault(row["network"], Counter())[row["status"]] += 1
                    if row["status"] != "pass":
                        classes[row["class"]] += 1
                        failures.append(row)
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    status = sum(networks.values(), Counter())
    require(status.total() == len(tests), "Lost a test")
    report = {"engine": args.engine, "pinsSha256": hashlib.sha256(args.pins.read_bytes()).hexdigest(), "pinnedTests": pinned,
              "selected": {"tests": len(tests), "blocks": blocks}, "status": status, "class": classes, "networks": networks,
              "faults": faults, "failures": failures}
    with args.out.open("x") as out:
        json.dump(report, out, indent=1)
        out.write("\n")
    print(f"{status['pass']}/{len(tests)} tests pass, with {blocks} blocks. {len(tests)} of {pinned} pinned tests selected")
    for row in failures[:20]:
        print(row["status"], row["class"], row["id"], row["test"])
    if len(failures) > 20:
        print(f"{len(failures) - 20} more in {args.out}")
    loose = [f for f in faults if not f["guilty"]]
    for fault in loose:
        print(f"{fault['class']} did not recur after splitting the batch at {fault['cases'][0]}: {fault['detail']}")
    return 0 if status["pass"] == len(tests) and not loose else 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", type=Path, help="Folder from freeze.py")
    p.add_argument("--engine", required=True, help="Command that reads tests and writes replies")
    p.add_argument("--out", type=Path, required=True, help="New JSON file with the totals and every test that did not pass")
    p.add_argument("--pins", type=Path, default=ROOT / "evidence/block-corpus/summary.json", help="Reviewed counts and digests")
    p.add_argument("--network", action="append", help="Only this network, such as Osaka. Repeatable")
    p.add_argument("--id", action="append", help="Only this test, by id or by its full EELS name. Repeatable")
    p.add_argument("--jobs", type=int, default=4, help="Batches at a time")
    p.add_argument("--batch", type=int, default=64, help="Most tests for each engine process")
    p.add_argument("--timeout", type=float, default=120, help="Seconds for each engine process, thus for each batch")
    p.add_argument("--isolate", type=int, default=20, help="Stop splitting bad batches after this many isolated tests")
    return run(p.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError, BrokenExecutor) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
