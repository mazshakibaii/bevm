#!/usr/bin/env python3
"""Compare BEVM with REVM, and with Geth, on generated transactions. See README.md.

`run` makes cases from a seed. `night` does so on every fork for a set time. `replay` runs saved cases again. Exit 0 when
the engines agree on every case that both could run, 1 for any difference, 2 when the run itself failed. An `unsupported`
reply is counted, never a difference.
"""
import argparse
from collections import Counter
from itertools import islice
import json
from multiprocessing import Pool
from pathlib import Path
import random
import re
import subprocess
import sys
import time

import generate

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "state"))
from corpus_score import execute, reason_table
from harness import EXCEPTION, Malformed, Stop, check_reply, hashes, parse, require

STATE = Path(__file__).resolve().parents[1] / "state"
REASONS = [STATE / "revm/reasons.json", STATE / "corpus_reasons.json"]
# The differences that are explained, by cause. `cause` puts one of these names before a difference only if the cause
# accounts for all of it. `night` counts them, and anything else fails it.
KNOWN = {
    "account with only storage": "#111. BEVM follows EIP-7610 and refuses to create there. The others create",
    "empty account 3": "REVM and Geth delete an empty account 3 that a failed transaction touched. BEVM and the specification keep it",
    "gas limit over 32 bits": "REVM accepts a gas limit over 2^32 - 1 on Amsterdam. EIP-8037 forbids it",
    "named like the specification": "Both refuse. The specification gives BEVM's reason, and the other engine checks in another order",
    "no name in the specification": "Both refuse for different reasons, and the specification can't decode the transaction",
    "integer too wide": "Both refuse. BEVM's decoder names an integer over its type before any other fault",
}
WIDE = {"NONCE_OVERFLOW": ("nonce",), "GASLIMIT_OVERFLOW": ("gasLimit",), "VALUE_OVERFLOW": ("value",),
        "GASPRICE_OVERFLOW": ("gasPrice", "maxFeePerGas", "maxPriorityFeePerGas", "maxFeePerBlobGas")}


def answers(command, rows, timeout):
    """One reply for each row. A batch that fails is split until the guilty rows stand alone. One that is late runs row by row, with more time."""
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
    if state == "timeout":
        return {i: reply for row in rows for i, reply in answers(command, [row], 4 * timeout).items()}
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
    """BEVM and the engine that it is compared with: `revm`, `geth` or `eels`."""

    def __init__(self, args, name="revm"):
        self.args, self.name, self.reasons = args, name, reason_table(REASONS)

    def ask(self, command, rows):
        return {i: plain(r) for i, r in answers(command, rows, self.args.timeout).items()}

    def pairs(self, rows, bevm=None):
        """{id: (outcome, detail, BEVM's reply, the other's reply)}. REVM's state root is compared too, each from its own program."""
        bevm, other = bevm or self.ask(self.args.bevm, rows), self.ask(getattr(self.args, self.name), rows)
        out = {r["id"]: (*compare(bevm[r["id"]], other[r["id"]], self.reasons, self.name), bevm[r["id"]], other[r["id"]]) for r in rows}
        if self.name != "revm":
            return out
        same = [i for i, r in out.items() if r[0] == "agrees"]
        left = hashes(self.args.check_roots, [bevm[i] for i in same], self.args.timeout)
        right = hashes(self.args.roots, [other[i] for i in same], self.args.timeout)
        for i in same:
            if left[i] != right[i]:
                out[i] = ("differs", "stateRoot", *out[i][2:])
        return out

    def one(self, case):
        (result,) = self.pairs([generate.row(case)]).values()
        return result


def cause(engines, case, detail, bevm, other):
    """The difference, with a name of KNOWN before it if that explains every part of it."""
    if detail.startswith("refusal: "):
        name = refusal(engines, case, bevm)
    elif case["fork"] == "Amsterdam" and detail == f"bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, {engines.name} accepted" and case["tx"]["gasLimit"] >> 32:
        # Nothing of this transaction was compared. The same one with the highest limit is.
        name = engines.one({**case, "tx": {**case["tx"], "gasLimit": (1 << 32) - 1}})[0] == "agrees" and "gas limit over 32 bits"
    elif bevm["status"] != "accepted" or other["status"] != "accepted":
        name = None
    elif only_account_3(bevm, other):
        name = "empty account 3"
    else:
        name = only_storage(engines, case, bevm) and "account with only storage"
    return f"{name}: {detail}" if name else detail


def refusal(engines, case, bevm):
    """Why two engines name different faults, by the specification. None without it, or if it names a third one."""
    if not engines.args.eels:
        return None
    outcome = "differs"
    if engines.name != "eels":
        eels = engines.ask(engines.args.eels, [generate.row(case)])[case["id"]]
        outcome = compare(bevm, eels, engines.reasons, "eels")[0]
    if outcome == "refused":
        return "named like the specification"
    if outcome == "unnamed":
        return "no name in the specification"
    fields = WIDE.get(exception(bevm["reason"], engines.reasons), ())
    return any(case["tx"].get(n, 0) >> (64 if n in ("nonce", "gasLimit") else 256) for n in fields) and "integer too wide" or None


def only_account_3(bevm, other):
    """A failed transaction, and the same replies but for an empty account 3 that only BEVM keeps."""
    three = "0x" + "3".zfill(40)
    left = {a: x for a, x in bevm["post"].items() if a != three}
    return (bevm["post"].get(three) == {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}} and not bevm["success"]
            and {**bevm, "post": left} == other)


def only_storage(engines, case, bevm):
    """Is BEVM's refusal to create at an account with only storage (EIP-7610) all that sets the replies apart?"""
    lone = {a: x for a, x in case["pre"].items() if x["storage"] and x["nonce"] == "0x00" and x["code"] == "0x"}
    # Without the storage both create, and must agree.
    if not lone or engines.one({**case, "pre": case["pre"] | {a: {**x, "storage": {}} for a, x in lone.items()}})[0] != "agrees":
        return False
    # With a nonce both refuse, by an older rule. BEVM's reply must be the other's reply to that, but for the nonce.
    outcome, _, _, blocked = engines.one({**case, "pre": case["pre"] | {a: {**x, "nonce": "0x01"} for a, x in lone.items()}})
    if outcome != "agrees":
        return False
    post = {a: {**x, "nonce": "0x00"} if a in lone else x for a, x in blocked["post"].items()}
    return compare(bevm, {**blocked, "post": post}, engines.reasons)[0] == "agrees"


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
    # Every fork gets its first batch, even if the one before it took longer than its share.
    if args.end and first > args.start and time.monotonic() > args.end:
        return None
    engines = {name: Engines(args, name) for name in ("revm", "geth", "eels") if getattr(args, name)}
    count, seen = Counter(), Counter()
    cases = [generate.make(args.seed, n, args.fork, args.faults) for n in range(first, last)]
    kept = []
    for again in (True, False):
        rows = [generate.row(c) for c in cases]
        results = engines["revm"].pairs(rows)
        bevm = {i: r[2] for i, r in results.items()}
        found = {"revm": results}
        # An id is SEED:NUMBER, or SEED:NUMBER:gas, and a seed may hold a colon.
        sample = [r for r in rows if int(r["id"][len(args.seed) + 1:].split(":")[0]) % args.judge_every == 0]
        for name, some in (("geth", rows), ("eels", sample)):
            if name in engines and some:
                found[name] = engines[name].pairs(some, bevm)
        covered = answers(args.coverage, rows, args.timeout) if args.coverage else {}
        for case, row in zip(cases, rows):
            for name in found:
                if case["id"] not in found[name]:
                    continue
                outcome, detail, ours, other = found[name][case["id"]]
                if outcome == "differs":
                    detail = cause(engines[name], case, detail, ours, other)
                    if args.known and re.match(args.known, detail):
                        outcome = "known"
                count[name, outcome, detail] += 1
                if outcome == "differs":
                    kept.append(judged(engines[name], {"case": case, "input": row, "engine": name, "difference": detail, "bevm": ours, name: other}))
            revm = results[case["id"]][3]
            kind = case["tx"]["type"]
            status = "accepted" if revm["status"] == "accepted" else "refused" if revm["status"] == "invalid" else revm["status"]
            seen[f"type {kind} {status}"] += 1
            if status == "accepted":
                seen["creation" if case["tx"]["to"] == "0x" else "call"] += 1
                seen["success" if revm["success"] else "failure"] += 1
                seen["with logs"] += bool(revm["logs"])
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
    return last - first, count, seen, kept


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
            outcome, *rest = results[c["id"]]
            if outcome == "differs" and difference.endswith(rest[0]) and cause(engines, c, *rest) == difference:
                return c
    return None


def save(args, folder, kept, shrinking):
    """Write the first cases of each kind of difference, with the first one cut down. {(engine, difference): the last file of its kind}"""
    kinds, files = {}, {}
    for item in kept:
        kinds.setdefault((item["engine"], item["difference"]), []).append(item)
    for number, (kind, items) in enumerate(sorted(kinds.items(), key=lambda x: -len(x[1])), 1):
        engines = Engines(args, kind[0])
        for n, item in enumerate(items[:args.keep]):
            name = f"{number:02}-{re.sub('[^A-Za-z0-9]+', '-', ' '.join(kind).removeprefix('revm '))[:60].strip('-')}-{n}"
            write(folder / f"{name}.json", item)
            files.setdefault(kind, f"{name}.json")
            if n == 0 and (seconds := shrinking(len(kinds) - number + 1)) > 0:
                case = shrink(engines, item["case"], kind[1], seconds)
                files[kind] = f"{name}-small.json"
                write(folder / files[kind], judged(engines, describe(engines, case)))
    return files


def describe(engines, case):
    row = generate.row(case)
    outcome, detail, bevm, other = engines.pairs([row])[case["id"]]
    return {"case": case, "input": row, "engine": engines.name, "difference": cause(engines, case, detail, bevm, other) if outcome == "differs" else None,
            "bevm": bevm, engines.name: other}


def judged(engines, item):
    """Add the specification's reply and which engines it agrees with. `unnamed` says that it also refuses."""
    if not engines.args.eels or engines.name == "eels":
        return item
    row = item["input"]
    reply = engines.ask(engines.args.eels, [row])[row["id"]]
    right = [who for who in ("bevm", engines.name) if compare(item[who], reply, engines.reasons, "eels")[0] in ("agrees", "refused")]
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


def tally(count, engine):
    """{outcome: {total, detail: count}} for one engine."""
    out = {}
    for (name, outcome, detail), n in count.most_common():
        if name == engine:
            out.setdefault(outcome, {})[detail] = n
    return {k: {"total": sum(v.values()), **v} for k, v in out.items()}


def fuzz(args):
    """(report, the cases that differ)"""
    jobs = [(args, n, min(n + args.batch, args.start + args.cases)) for n in range(args.start, args.start + args.cases, args.batch)]
    generated, count, seen, kept = 0, Counter(), Counter(), []
    with Pool(args.jobs) as pool:
        # Batches start in order, so those that ran before the time was up are the first ones.
        for part in pool.imap(batch, jobs):
            if part is None:
                break
            generated += part[0]
            count += part[1]
            seen += part[2]
            kept += part[3]
            if args.stop and kept:
                break
    outcomes = tally(count, "revm")
    total = sum(x["total"] for x in outcomes.values())
    report = {"seed": args.seed, "start": args.start, "generated": generated, "fork": args.fork, "faults": args.faults, "transactions": total,
              "outcomes": outcomes}
    if args.geth:
        report["geth"] = tally(count, "geth")
        require(sum(x["total"] for x in report["geth"].values()) == total, "Lost a case")
    report |= {"transactionTypes": {k: n for k, n in sorted(seen.items()) if k.startswith("type ")},
               "accepted": {k: seen[k] for k in ("call", "creation", "success", "failure", "with logs")}}
    if kept:
        report["firstDifference"] = kept[0]["case"]["id"]
    if args.coverage:
        report["reached"] = share(seen, args.fork)
    if args.eels:
        sides = {}
        for item in kept:
            if "eelsAgreesWith" in item:
                sides.setdefault(item["difference"], Counter())[" and ".join(item["eelsAgreesWith"]) or "neither"] += 1
        report["eelsAgreesWith"] = sides
        report["eelsSample"] = tally(count, "eels")
    return report, kept


def run(args):
    args.out.mkdir()
    report, kept = fuzz(args)
    write(args.out / "summary.json", report)
    save(args, args.out, kept, lambda left: args.shrink)
    print(json.dumps(report, indent=1))
    return int(bool(kept))


def night(args):
    """Every fork for its share of the time. night.json holds the range, the commit, the counts and one small case for each new difference."""
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=STATE, text=True, capture_output=True, check=True).stdout.strip()
    args.out.mkdir()
    args.known, start, spent = "|".join(re.escape(f"{name}: ") for name in KNOWN), time.monotonic(), 0
    # Osaka and Amsterdam are what a node runs. The 13 others get as much as those two together.
    shares = {fork: 13 if fork in ("Osaka", "Amsterdam") else 2 for fork in generate.FORKS}
    result, kept = {"commit": commit, "seed": args.seed, "forks": {}, "new": []}, []
    for args.fork, part in shares.items():
        spent += part
        args.end = start + args.seconds * spent / sum(shares.values())
        report, more = fuzz(args)
        # At once, so that a night that fails later still says which cases ran.
        write(args.out / f"{args.fork}.json", report)
        for name in ("outcomes", "geth", "eelsSample"):
            check_compared(args.fork, name, report.get(name))
        result["forks"][args.fork] = report
        kept += more
    # Cutting down takes a quarter of the time at most, however many kinds there are.
    end = time.monotonic() + args.seconds / 4
    files = save(args, args.out, kept, lambda left: min(args.shrink, (end - time.monotonic()) / left))
    for (engine, difference), file in files.items():
        same = [x["case"] for x in kept if (x["engine"], x["difference"]) == (engine, difference)]
        result["new"].append({"engine": engine, "difference": difference, "transactions": len(same), "forks": sorted({c["fork"] for c in same}),
                              "first": same[0]["id"], "file": file})
    write(args.out / "night.json", result)
    print(json.dumps(result, indent=1))
    return int(bool(kept))


def check_compared(fork, name, outcomes):
    """An engine that mostly breaks or says `unsupported` has compared nothing. That is a failed run, neither a clean one nor a difference."""
    if outcomes is None:
        return
    total = sum(x["total"] for x in outcomes.values())
    lost = outcomes.get("unsupported", {}).get("total", 0) + sum(n for k, n in outcomes.get("differs", {}).items() if re.match(r"\w+ (broken|error): ", k))
    require(total > 2 * lost, f"{fork}, {name}: only {total - lost} of {total} transactions were compared")


def replay(args):
    bad = 0
    for path in args.files:
        saved = json.loads(path.read_text())
        # The saved bytes, not new ones, so a later change of the generator cannot change the case.
        row = saved["input"]
        for name in ("revm", "geth", "eels"):
            if getattr(args, name):
                engines = Engines(args, name)
                outcome, detail, bevm, other = engines.pairs([row])[row["id"]]
                bad |= outcome == "differs"
                print(json.dumps(judged(engines, {"file": path.name, "engine": name, "outcome": outcome, "detail": detail, "input": row,
                                                  "bevm": bevm, name: other}), indent=1))
    return int(bad)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    engines = argparse.ArgumentParser(add_help=False)
    engines.add_argument("--bevm", required=True, help="Engine command that adapters/state/harness.py takes")
    engines.add_argument("--revm", required=True, help="Reference engine command")
    engines.add_argument("--roots", required=True, help="Root command for REVM's state")
    engines.add_argument("--check-roots", required=True, help="Root command for BEVM's state")
    engines.add_argument("--geth", help="Geth as an engine command, for every case")
    engines.add_argument("--judge", dest="eels", help="The specification as an engine command, for differences and a sample")
    engines.add_argument("--timeout", type=float, default=300, help="Seconds for each program and batch")
    sub = p.add_subparsers(dest="action", required=True)
    r = sub.add_parser("run", parents=[engines])
    n = sub.add_parser("night", parents=[engines])
    for q in (r, n):
        q.add_argument("out", type=Path, help="New directory for the summary and one file per saved case")
        q.add_argument("--edges", type=float, default=0.25, help="Share of accepted cases that run again with a tighter gas limit")
        q.add_argument("--judge-every", type=int, default=50, help="With --judge, also check every Nth case")
        q.add_argument("--jobs", type=int, default=2)
        q.add_argument("--keep", type=int, default=3, help="Saved cases for each kind of difference")
        q.add_argument("--shrink", type=float, default=300, help="Most seconds to cut down each kind of difference, or 0")
    r.add_argument("--seed", default="1")
    r.add_argument("--start", type=int, default=0, help="First case number")
    r.add_argument("--cases", type=int, default=1000, help="Cases to generate, before the gas follow-ups")
    r.add_argument("--fork", choices=generate.FORKS, default="Osaka")
    r.add_argument("--faults", type=int, default=0, help="Put this many faults in every transaction, in place of one or two in an eighth of them")
    r.add_argument("--coverage", help="REVM adapter built with coverage.patch")
    r.add_argument("--batch", type=int, default=250, help="Cases per engine process")
    r.add_argument("--stop", action="store_true", help="Stop after the first batch with a difference")
    r.add_argument("--known", help="Regular expression for the start of differences that are only counted, not saved or failed")
    r.set_defaults(end=None)
    n.add_argument("--seed", required=True, help="Must be new, or the night repeats another one")
    n.add_argument("--seconds", type=float, required=True, help="Time to compare. Cutting down takes up to a quarter more")
    n.add_argument("--cases", type=int, default=1_000_000, help="Most cases for each fork")
    # Small batches, because the time is only looked at between them.
    n.set_defaults(start=0, faults=0, coverage=None, batch=50, stop=False)
    again = sub.add_parser("replay", parents=[engines])
    again.add_argument("files", type=Path, nargs="+")
    args = p.parse_args()
    if args.action != "replay":
        require(min(args.cases, args.jobs, args.batch, args.keep, args.judge_every) > 0 and 0 <= args.edges <= 1, "Limits must be positive")
    return {"run": run, "night": night, "replay": replay}[args.action](args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print("ERROR", type(exc).__name__, exc, file=sys.stderr)
        sys.exit(2)
