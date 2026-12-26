#!/usr/bin/env python3
"""Compare BEVM with REVM on generated transactions. See README.md.

`run` makes cases from a seed. `replay` runs saved cases again. Exit 0 when the engines agree on every case that both
could run, 1 for any difference, 2 when the run itself failed. An `unsupported` reply is counted, never a difference.
"""
import argparse
from collections import Counter
from itertools import islice
import json
from multiprocessing import Pool
from pathlib import Path
import random
import re
import sys
import time

import generate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "state"))
from corpus_score import execute, reason_table
from harness import EXCEPTION, Malformed, Stop, check_reply, hashes, parse, require

STATE = Path(__file__).resolve().parents[1] / "state"
REASONS = [STATE / "revm/reasons.json", STATE / "corpus_reasons.json"]


def answers(command, rows, timeout):
    """One reply for each row. A batch that fails is split until the guilty rows stand alone."""
    state, text = execute(command, rows, timeout)
    if state == "ok":
        try:
            found = parse(text, command)
            require(set(found) == {r["id"] for r in rows}, "replies are missing or extra")
            return found
        except Stop as exc:
            state, text = "garbage", str(exc)
    if len(rows) == 1:
        return {rows[0]["id"]: {"id": rows[0]["id"], "status": "broken", "reason": f"{state}: {text}"}}
    half = len(rows) // 2
    return answers(command, rows[:half], timeout) | answers(command, rows[half:], timeout)


def plain(reply):
    """The reply in the harness's one spelling, or `broken`."""
    if reply["status"] == "broken":
        return reply
    try:
        return check_reply(reply)
    except Malformed as exc:
        return {"id": reply["id"], "status": "broken", "reason": f"malformed: {exc}"}


def words(reason):
    """A reason without its numbers, to group equal ones."""
    return re.sub(r"0x[0-9a-fA-F]+|\d+", "N", reason)


def exception(reason, reasons):
    """The test suite's name for a refusal, or None for an engine's own wording that no table entry explains."""
    mapped = {name for pattern, name in reasons.items() if re.fullmatch(pattern, reason)}
    require(len(mapped) < 2, f"Reason table is ambiguous for {reason}")
    match = EXCEPTION.match(reason)
    name = mapped.pop() if mapped else match[1] if match else ""
    return name if re.fullmatch(r"[A-Z0-9_]*_[A-Z0-9_]*", name) else None


def compare(bevm, other, reasons, name="revm"):
    """(outcome, detail). The outcome is `agrees`, `refused`, `unnamed`, `unsupported` or `differs`."""
    for who, reply in (("bevm", bevm), (name, other)):
        if reply["status"] in ("broken", "error"):
            return "differs", f"{who} {reply['status']}: {words(reply['reason'])}"
    limits = [f"{who}: {words(r['reason'])}" for who, r in (("bevm", bevm), (name, other)) if r["status"] == "unsupported"]
    if limits:
        return "unsupported", ", ".join(limits)
    if bevm["status"] != other["status"]:
        return "differs", ", ".join(f"{who} {r['status']}" + (f" {words(r['reason'])}" if "reason" in r else "")
                                    for who, r in (("bevm", bevm), (name, other)))
    if bevm["status"] == "invalid":
        left, right = (exception(r["reason"], reasons) for r in (bevm, other))
        if left and left == right:
            return "refused", left
        detail = f"bevm {words(bevm['reason'])}, {name} {words(other['reason'])}"
        return ("differs", f"refusal: {detail}") if left and right else ("unnamed", detail)
    fields = [f for f in ("success", "gasUsed", "output", "logs", "post") if bevm[f] != other[f]]
    return ("differs", " ".join(fields)) if fields else ("agrees", "success" if bevm["success"] else "failure")


class Engines:
    def __init__(self, args):
        self.args, self.reasons = args, reason_table(REASONS)

    def ask(self, command, rows):
        return {i: plain(r) for i, r in answers(command, rows, self.args.timeout).items()}

    def pairs(self, rows):
        """{id: (outcome, detail, BEVM's reply, REVM's reply)}. State roots are compared too, each from its own program."""
        bevm, revm = self.ask(self.args.bevm, rows), self.ask(self.args.revm, rows)
        out = {r["id"]: (*compare(bevm[r["id"]], revm[r["id"]], self.reasons), bevm[r["id"]], revm[r["id"]]) for r in rows}
        same = [i for i, r in out.items() if r[0] == "agrees"]
        left = hashes(self.args.check_roots, [bevm[i] for i in same], self.args.timeout)
        right = hashes(self.args.roots, [revm[i] for i in same], self.args.timeout)
        for i in same:
            if left[i] != right[i]:
                out[i] = ("differs", "stateRoot", *out[i][2:])
        return out


def cause(engines, case, detail):
    """The difference, with a prefix if it goes away without the storage of accounts that have nothing else (EIP-7610) or without account 3."""
    lone = {a: {**x, "storage": {}} for a, x in case["pre"].items() if x["storage"] and x["nonce"] == "0x00" and x["code"] == "0x"}
    third = {a: x for a, x in case["pre"].items() if int(a, 16) != 3}
    for label, pre in (("account with only storage", case["pre"] | lone), ("empty account 3", third)):
        if pre != case["pre"]:
            (outcome, *_), = engines.pairs([generate.row({**case, "pre": pre})]).values()
            if outcome == "agrees":
                return f"{label}: {detail}"
    return detail


def edges(rng, case, reply):
    """The same transaction with a gas limit around or below what it used."""
    used, least = reply["gasUsed"], max(generate.intrinsic(case["tx"], case["fork"]))
    limit = rng.choice((used, used - 1, used + 1, rng.randint(least, max(used, least)), rng.randint(least, max(used, least))))
    budget = generate.FORKS[case["fork"]]["budget"]
    if case["tx"]["gasLimit"] > budget and rng.random() < 0.5:
        # Keep a reserve, but a smaller one.
        limit = rng.randint(budget, min(case["tx"]["gasLimit"], budget + used))
    return {**case, "id": case["id"] + ":gas", "tx": {**case["tx"], "gasLimit": max(limit, least)}}


def batch(job):
    args, first, last = job
    engines = Engines(args)
    count, seen = Counter(), Counter()
    cases = [generate.make(args.seed, n, args.fork, args.faults) for n in range(first, last)]
    kept, sampled = [], []
    for again in (True, False):
        rows = [generate.row(c) for c in cases]
        results = engines.pairs(rows)
        # An id is SEED:NUMBER, or SEED:NUMBER:gas, and a seed may hold a colon.
        sample = [r for r in rows if args.judge and int(r["id"][len(args.seed) + 1:].split(":")[0]) % args.judge_every == 0]
        for i, reply in (engines.ask(args.judge, sample) if sample else {}).items():
            sampled.append((i, *compare(results[i][2], reply, engines.reasons, "eels")))
        covered = answers(args.coverage, rows, args.timeout) if args.coverage else {}
        for case, row in zip(cases, rows):
            outcome, detail, bevm, revm = results[case["id"]]
            if outcome == "differs":
                detail = cause(engines, case, detail)
                if args.known and re.match(args.known, detail):
                    outcome = "known"
            count["total"] += 1
            count[f"{outcome}: {detail}"] += 1
            kind = case["tx"]["type"]
            status = "accepted" if revm["status"] == "accepted" else "refused" if revm["status"] == "invalid" else revm["status"]
            seen[f"type {kind} {status}"] += 1
            if status == "accepted":
                seen["creation" if case["tx"]["to"] == "0x" else "call"] += 1
                seen["success" if revm["success"] else "failure"] += 1
                seen["with logs"] += bool(revm["logs"])
            if outcome == "differs":
                kept.append(judged(engines, {"case": case, "input": row, "difference": detail, "bevm": bevm, "revm": revm}))
            if case["id"] in covered and "seen" in covered[case["id"]]:
                reply = covered[case["id"]]
                for name, what in reply.pop("seen").items():
                    seen.update({f"{name} {what}": 1} if name == "depth" else {f"{name} {k}": n for k, n in what.items()})
                require(plain(reply) == revm, f"the coverage build answers {case['id']} differently")
        if not again or not args.edges:
            break
        rng = random.Random(f"{args.seed}:{first}:edges")
        cases = [edges(rng, c, results[c["id"]][3]) for c in cases
                 if results[c["id"]][3]["status"] == "accepted" and "damage" not in c["tx"] and rng.random() < args.edges]
        if not cases:
            break
    return count, seen, kept, sampled


def smaller(case):
    """Groups of simpler variants of a case, coarse ones first. Each variant is a whole case, and a group may be empty."""
    def with_tx(**changes):
        return {**case, "tx": {**case["tx"], **changes}}

    def with_account(address, **changes):
        return {**case, "pre": {**case["pre"], address: {**case["pre"][address], **changes}}}

    tx, pre = case["tx"], case["pre"]
    yield [{**case, "pre": {a: {**x, "code": "0x", "storage": {}} for a, x in pre.items()}, "tx": {**tx, "data": "0x"}}]
    yield [{**case, "pre": {k: v for k, v in pre.items() if k != a}} for a in pre]
    yield [with_tx(**{name: tx[name][:n] + tx[name][n + 1:]}) for name in ("accessList", "authorizationList", "blobVersionedHashes")
           for n in range(len(tx.get(name, ())))]
    legacy = {k: tx[k] for k in ("key", "chainId", "nonce", "gasLimit", "to", "value", "data", "fault", "damage") if k in tx}
    yield [{**case, "tx": {**legacy, "type": 0, "gasPrice": tx.get("gasPrice", tx.get("maxFeePerGas")), "protected": True}}] if tx["type"] else []
    yield [with_tx(value=0)]
    yield [with_account(a, storage={k: v for k, v in x["storage"].items() if k != slot}) for a, x in pre.items() for slot in x["storage"]]
    code = [(x["code"], lambda new, a=a: with_account(a, code=new)) for a, x in pre.items()]
    code.append((tx["data"], lambda new: with_tx(data=new)))
    longest = max(len(text) for text, _ in code) // 2
    size = 1 << 16
    # Long code is only cut in pieces of a thousandth, or each round would take minutes.
    while size and size * 1000 >= longest:
        # Without the bytes, then with JUMPDESTs in their place, which keeps every jump target.
        yield [put(text[:at] + fill + text[at + 2 * size:]) for text, put in code if len(text) > size for at in range(2, len(text), 2 * size)
               for fill in ("", "5b" * min(size, (len(text) - at) // 2))]
        size //= 2


def shrink(engines, case, difference, seconds):
    """A small variant that still differs in the same way. It ends after a whole pass without a smaller one, or when time is up."""
    end, changed = time.monotonic() + seconds, True
    while changed and time.monotonic() < end:
        changed, group = False, 0
        while (variants := next(islice(smaller(case), group, None), None)) is not None:
            found = still(engines, [c for c in variants if c != case], difference, end)
            if found:
                case, changed = {**found, "id": case["id"]}, True
            else:
                group += 1
    return case


def still(engines, group, difference, end):
    """The first case of the group that differs in the same way, or None."""
    group = [{**c, "id": str(n)} for n, c in enumerate(group)]
    for at in range(0, len(group), 100):
        if time.monotonic() > end:
            return None
        part = group[at:at + 100]
        results = engines.pairs([generate.row(c) for c in part])
        for c in part:
            outcome, detail = results[c["id"]][:2]
            if outcome == "differs" and difference.endswith(detail) and cause(engines, c, detail) == difference:
                return c
    return None


def save(engines, args, folder, kept):
    """Write the first cases of each kind of difference, with the first one cut down."""
    kinds = {}
    for item in kept:
        kinds.setdefault(item["difference"], []).append(item)
    for number, (difference, items) in enumerate(sorted(kinds.items(), key=lambda x: -len(x[1])), 1):
        for n, item in enumerate(items[:args.keep]):
            name = f"{number:02}-{re.sub('[^A-Za-z0-9]+', '-', difference)[:60].strip('-')}-{n}"
            write(folder / f"{name}.json", item)
            if n == 0 and args.shrink:
                case = shrink(engines, item["case"], difference, args.shrink)
                write(folder / f"{name}-small.json", judged(engines, describe(engines, case)))


def describe(engines, case):
    row = generate.row(case)
    outcome, detail, bevm, revm = engines.pairs([row])[case["id"]]
    return {"case": case, "input": row, "difference": cause(engines, case, detail) if outcome == "differs" else None, "bevm": bevm, "revm": revm}


def judged(engines, item):
    """Add the specification's reply and which engines it agrees with. `unnamed` says that it also refuses."""
    if not engines.args.judge:
        return item
    row = item["input"]
    reply = engines.ask(engines.args.judge, [row])[row["id"]]
    right = [who for who in ("bevm", "revm") if compare(item[who], reply, engines.reasons, "eels")[0] in ("agrees", "refused")]
    return {**item, "eels": reply, "eelsAgreesWith": right}


def write(path, value):
    with path.open("x") as out:
        json.dump(value, out, indent=1)
        out.write("\n")


def share(seen, fork):
    """What the accepted cases reached, by the coverage build."""
    rules, reached = generate.FORKS[fork], lambda name: {k[len(name) + 1:]: n for k, n in seen.items() if k.startswith(name + " ")}
    opcodes = {int(k): n for k, n in reached("opcodes").items()}
    natives = {int(k, 16): n for k, n in reached("precompiles").items()}
    missed = sorted(name for name, op in rules["opcodes"].items() if op not in opcodes)
    return {"opcodes": f"{len(rules['opcodes']) - len(missed)} of {len(rules['opcodes'])}", "opcodesMissed": missed,
            "rarestOpcodes": dict(sorted(((n, opcodes[o]) for n, o in rules["opcodes"].items() if o in opcodes), key=lambda x: x[1])[:10]),
            "precompiles": f"{sum(a in natives for a in rules['precompiles'])} of {len(rules['precompiles'])}",
            "precompileCalls": {str(a): natives[a] for a in rules["precompiles"] if a in natives},
            "deepestFrame": max(map(int, reached("depth")), default=0), "frameEnds": dict(sorted(reached("ends").items(), key=lambda x: -x[1]))}


def run(args):
    require(min(args.cases, args.jobs, args.batch, args.keep, args.judge_every) > 0 and 0 <= args.edges <= 1, "Limits must be positive")
    args.out.mkdir()
    jobs = [(args, n, min(n + args.batch, args.start + args.cases)) for n in range(args.start, args.start + args.cases, args.batch)]
    count, seen, kept, sampled = Counter(), Counter(), [], []
    with Pool(args.jobs) as pool:
        for part in pool.imap(batch, jobs):
            count += part[0]
            seen += part[1]
            kept += part[2]
            sampled += part[3]
            if args.stop and kept:
                break
    total = count.pop("total")
    require(sum(count.values()) == total, "Lost a case")
    outcomes = {}
    for name, n in count.most_common():
        outcome, detail = name.split(": ", 1)
        outcomes.setdefault(outcome, {})[detail] = n
    report = {"seed": args.seed, "start": args.start, "generated": args.cases, "fork": args.fork, "faults": args.faults, "transactions": total,
              "outcomes": {k: {"total": sum(v.values()), **v} for k, v in outcomes.items()},
              "transactionTypes": {k: n for k, n in sorted(seen.items()) if k.startswith("type ")},
              "accepted": {k: seen[k] for k in ("call", "creation", "success", "failure", "with logs")}}
    if kept:
        report["firstDifference"] = kept[0]["case"]["id"]
    if args.judge:
        sides = {}
        for item in kept:
            sides.setdefault(item["difference"], Counter())[" and ".join(item["eelsAgreesWith"]) or "neither"] += 1
        report["eelsAgreesWith"] = sides
    if args.coverage:
        report["reached"] = share(seen, args.fork)
    if args.judge:
        report["eelsSample"] = dict(Counter(outcome for _, outcome, _ in sampled))
        report["eelsDifferences"] = [row for row in sampled if row[1] == "differs"]
    write(args.out / "summary.json", report)
    save(Engines(args), args, args.out, kept)
    print(json.dumps(report, indent=1))
    return int(bool(kept) or bool(report.get("eelsDifferences")))


def replay(args):
    engines, bad = Engines(args), 0
    for path in args.files:
        saved = json.loads(path.read_text())
        # The saved bytes, not new ones, so a later change of the generator cannot change the case.
        row = saved["input"]
        outcome, detail, bevm, revm = engines.pairs([row])[row["id"]]
        bad |= outcome == "differs"
        print(json.dumps(judged(engines, {"file": path.name, "outcome": outcome, "detail": detail, "input": row, "bevm": bevm, "revm": revm}), indent=1))
    return int(bad)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    engines = argparse.ArgumentParser(add_help=False)
    engines.add_argument("--bevm", required=True, help="Engine command that adapters/state/harness.py takes")
    engines.add_argument("--revm", required=True, help="Reference engine command")
    engines.add_argument("--roots", required=True, help="Root command for REVM's state")
    engines.add_argument("--check-roots", required=True, help="Root command for BEVM's state")
    engines.add_argument("--judge", help="The specification as an engine command, for differences and a sample")
    engines.add_argument("--timeout", type=float, default=300, help="Seconds for each program and batch")
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run", parents=[engines])
    r.add_argument("out", type=Path, help="New directory for summary.json and one file per saved case")
    r.add_argument("--seed", default="1")
    r.add_argument("--start", type=int, default=0, help="First case number")
    r.add_argument("--cases", type=int, default=1000, help="Cases to generate, before the gas follow-ups")
    r.add_argument("--fork", choices=generate.FORKS, default="Osaka")
    r.add_argument("--faults", type=int, default=0, help="Put this many faults in every transaction, in place of one or two in an eighth of them")
    r.add_argument("--edges", type=float, default=0.25, help="Share of accepted cases that run again with a tighter gas limit")
    r.add_argument("--coverage", help="REVM adapter built with coverage.patch")
    r.add_argument("--judge-every", type=int, default=50, help="With --judge, also check every Nth case")
    r.add_argument("--batch", type=int, default=250, help="Cases per engine process")
    r.add_argument("--jobs", type=int, default=2)
    r.add_argument("--keep", type=int, default=3, help="Saved cases for each kind of difference")
    r.add_argument("--stop", action="store_true", help="Stop after the first batch with a difference")
    r.add_argument("--shrink", type=float, default=300, help="Most seconds to cut down each kind of difference, or 0")
    r.add_argument("--known", help="Regular expression for the start of differences that are only counted, not saved or failed")
    again = sub.add_parser("replay", parents=[engines])
    again.add_argument("files", type=Path, nargs="+")
    args = p.parse_args()
    return run(args) if args.action == "run" else replay(args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", type(exc).__name__, exc, file=sys.stderr)
        sys.exit(2)
