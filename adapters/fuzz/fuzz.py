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
import math
from multiprocessing import Pool
import os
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

# A program that had fewer seconds than this for one case isn't late. There was no time to compare the case.
FAIR = 10


def answers(command, rows, timeout, end=math.inf):
    """One reply for each row. A batch that fails is split until the guilty rows stand alone. `cut` says that `end` came too soon to tell."""
    left = end - time.monotonic()
    if left <= 0:
        return {r["id"]: {"id": r["id"], "status": "cut"} for r in rows}
    state, text = execute(command, rows, min(timeout, left if len(rows) == 1 else left / 3))
    if state == "ok":
        try:
            found = parse(text, command)
            require(set(found) == {r["id"] for r in rows}, "replies are missing or extra")
            return found
        except Stop as exc:
            state, text = "garbage", str(exc)
    if state == "timeout" and len(rows) == 1 and left < min(FAIR, timeout):
        return {rows[0]["id"]: {"id": rows[0]["id"], "status": "cut"}}
    if state == "timeout":
        text = "no result in time"  # Without the seconds, which differ from call to call.
    if len(rows) == 1:
        return {rows[0]["id"]: {"id": rows[0]["id"], "status": "broken", "reason": f"{state}: {text}"}}
    if state == "timeout":
        return alone(command, rows, timeout, end)
    half = len(rows) // 2
    return answers(command, rows[:half], timeout, end) | answers(command, rows[half:], timeout, end)


def alone(command, rows, timeout, end):
    """The rows of a late batch one by one. Those that are late again get more time last, so one that never ends costs the others nothing."""
    quick = min(timeout, (end - time.monotonic()) / 8)
    found = {i: reply for row in rows for i, reply in answers(command, [row], quick, end).items()}
    is_late = lambda row: found[row["id"]]["status"] == "broken" and found[row["id"]]["reason"].startswith("timeout: ")
    late = [r for r in rows if is_late(r)]
    for n, row in enumerate(late):
        more = min(4 * timeout, (end - time.monotonic()) / (len(late) - n))
        if more > quick:
            found |= answers(command, [row], more, end)
        if max(quick, more) < min(FAIR, timeout) and is_late(row):
            found[row["id"]] = {"id": row["id"], "status": "cut"}
    return found


def plain(reply):
    """The reply in the harness's one spelling, or `broken`."""
    if reply["status"] in ("broken", "cut"):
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
    """(outcome, detail). The outcome is `agrees`, `refused`, `unnamed`, `unsupported`, `differs` or, without a reply, `cut`."""
    if "cut" in (bevm["status"], other["status"]):
        return "cut", ""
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
        # One program may use two thirds of the time that is left, so that the next ones can still answer.
        now = time.monotonic()
        # The specification always gets a minute, or a bug of BEVM would be hidden for want of an answer.
        end = now + max(60 if command == self.args.eels else 0, (self.args.limit - now) * 2 / 3)
        return {i: plain(r) for i, r in answers(command, rows, self.args.timeout, end).items()}

    def pairs(self, rows, bevm=None):
        """{id: (outcome, detail, BEVM's reply, the other's reply)}. REVM's state root is compared too, each from its own program."""
        bevm, other = bevm or self.ask(self.args.bevm, rows), self.ask(getattr(self.args, self.name), rows)
        out = {r["id"]: (*compare(bevm[r["id"]], other[r["id"]], self.reasons, self.name), bevm[r["id"]], other[r["id"]]) for r in rows}
        if self.name != "revm":
            return out
        same = [i for i, r in out.items() if r[0] == "agrees"]
        # Without the roots the run stops, so they always get a few seconds.
        limit = lambda: max(10, min(self.args.timeout, self.args.limit - time.monotonic()))
        left = hashes(self.args.check_roots, [bevm[i] for i in same], limit())
        right = hashes(self.args.roots, [other[i] for i in same], limit())
        for i in same:
            if left[i] != right[i]:
                out[i] = ("differs", "stateRoot", *out[i][2:])
        return out

    def one(self, case):
        (result,) = self.pairs([generate.row(case)]).values()
        return result


def cause(engines, case, detail, bevm, other):
    """The difference, with a name of KNOWN before it if that explains every part of it."""
    others = engines.name != "eels"  # Two causes excuse BEVM because it follows the specification.
    if detail.startswith("refusal: "):
        name = refusal(engines, case, bevm)
    elif others and case["fork"] == "Amsterdam" and detail == f"bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, {engines.name} accepted" and case["tx"]["gasLimit"] >> 32:
        # Nothing of this transaction was compared. The same one with the highest limit is.
        name = engines.one({**case, "tx": {**case["tx"], "gasLimit": (1 << 32) - 1}})[0] == "agrees" and "gas limit over 32 bits"
    elif bevm["status"] != "accepted" or other["status"] != "accepted":
        name = None
    elif others and only_account_3(bevm, other):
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
    count, seen, hidden, unreached = Counter(), Counter(), False, 0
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
        # One question for the whole batch, because the specification is slow to start.
        doubt = {i for r in found.values() for i, x in r.items() if x[0] == "differs"} - found.get("eels", {}).keys()
        asked = engines["eels"].ask(args.eels, [r for r in rows if r["id"] in doubt]) if args.eels and doubt else {}
        for case, row in zip(cases, rows):
            here = {name: r[case["id"]] for name, r in found.items() if case["id"] in r}
            if "cut" in (r[0] for r in here.values()):
                unreached += 1
                continue
            replies = {"bevm": bevm[case["id"]], **{name: r[3] for name, r in here.items()}}
            if case["id"] in asked:
                replies["eels"] = asked[case["id"]]
            told, hits = [], []
            for name, (outcome, detail, ours, other) in here.items():
                if outcome == "differs":
                    detail = cause(engines[name], case, detail, ours, other)
                    if args.known and re.match(args.known, detail):
                        outcome = "known"
                told.append((name, outcome, detail))
                if outcome == "differs":
                    item = {"case": case, "input": row, "engine": name, "engines": [name], "difference": detail, "bevm": ours, name: other}
                    hits.append(judged(args, item, replies))
            if hits and all(x["ours"] for x in hits):
                # One bug of BEVM, however many engines show it.
                hits = [{**hits[0], "engines": [x["engine"] for x in hits]}]
            elif hits and args.public:
                hits, hidden = [], True
            kept += hits
            count.update(told)
            revm = replies["revm"]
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
        # Each case has its own stream, so that its follow-up doesn't depend on the cases before it.
        cases = [edges(rng, c, results[c["id"]][3]) for c in cases if results[c["id"]][3]["status"] == "accepted" and "damage" not in c["tx"]
                 and (rng := random.Random(f"{c['id']}:edges")).random() < args.edges]
        if not cases:
            break
    return last - first, count, seen, kept, hidden, unreached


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


def shrink(args, item, seconds):
    """A small variant that still differs in the same way, and may be shown if the first one may.

    It ends after a whole pass without a smaller one, or when time is up."""
    args.limit, trail, changed = time.monotonic() + seconds, [item], True
    while changed and time.monotonic() < args.limit:
        changed, group = False, 0
        while (variants := next(islice(smaller(trail[-1]["case"]), group, None), None)) is not None:
            found = still(args, [c for c in variants if c != trail[-1]["case"]], item)
            if found:
                trail.append(found)
                changed = True
            else:
                group += 1
    if not args.eels:
        return trail[-1]
    # A smaller case can show another bug. One question for all of them, because the specification is slow to start.
    args.limit = time.monotonic() + 60
    engines, rows = Engines(args, item["engine"]), [{**x["input"], "id": str(n)} for n, x in enumerate(trail)]
    asked = {name: engines.ask(getattr(args, name), rows) for name in ("revm", "geth", "eels") if getattr(args, name)}
    for n in reversed(range(len(trail))):
        small = judged(args, trail[n], {"bevm": trail[n]["bevm"], **{name: r[str(n)] | {"id": item["case"]["id"]} for name, r in asked.items()}})
        if small["ours"] or not item["ours"]:
            return small
    return item


def still(args, group, item):
    """The first case of the group that differs like the item, with its replies, or None."""
    engines = Engines(args, item["engine"])
    group = [{**c, "id": str(n)} for n, c in enumerate(group)]
    for at in range(0, len(group), 100):
        if time.monotonic() > args.limit:
            return None
        part = group[at:at + 100]
        results = engines.pairs([generate.row(c) for c in part])
        for c in part:
            outcome, detail, bevm, other = results[c["id"]]
            if outcome == "differs" and item["difference"].endswith(detail) and cause(engines, c, detail, bevm, other) == item["difference"]:
                name = {"id": item["case"]["id"]}
                return {**item, "case": c | name, "input": generate.row(c) | name, "bevm": bevm | name, engines.name: other | name}
    return None


def judged(args, item, replies=None):
    """Add the specification's reply, the engines that it agrees with and `ours`: BEVM alone is wrong, by the specification.

    Only then may a night show the case. Any other could be a bug of another project that its maintainers don't know."""
    if not args.eels:
        return {**item, "ours": False}
    engines, row = Engines(args, item["engine"]), item["input"]
    replies = {"bevm": item["bevm"], item["engine"]: item[item["engine"]]} if replies is None else replies
    for name in ("revm", "geth", "eels"):
        if getattr(args, name) and name not in replies:
            replies[name] = engines.ask(getattr(args, name), [row])[row["id"]]
    said = {name: compare(reply, replies["eels"], engines.reasons, "eels")[0] for name, reply in replies.items() if name != "eels"}
    right = [name for name, outcome in said.items() if outcome in ("agrees", "refused")]
    ours = (said.pop("bevm") == "differs" and bool(right) and item["engine"] in ("eels", *right)
            and all(x in ("agrees", "refused", "unnamed") for x in said.values()))
    return {**item, "eels": replies["eels"], "eelsAgreesWith": right, "ours": ours}


def difference(item):
    """What the item has in common with others of its cause. BEVM's own bug looks the same from every engine."""
    return re.sub(rf"\b{item['engine']}\b", "other", item["difference"]) if item["ours"] else item["difference"]


def kinds(kept):
    """[((engine or None, difference), items)], the most frequent first."""
    out = {}
    for item in kept:
        out.setdefault((None if item["ours"] else item["engine"], difference(item)), []).append(item)
    return sorted(out.items(), key=lambda x: -len(x[1]))


def save(folder, kept, keep, prefix=""):
    """Write the first cases of each kind. {kind: file of the first}"""
    files = {}
    for number, (kind, items) in enumerate(kinds(kept), 1):
        slug = re.sub("[^A-Za-z0-9]+", "-", " ".join(filter(None, kind)).removeprefix("revm "))[:60].strip("-")
        for n, item in enumerate(items[:keep]):
            name = f"{prefix}{number:02}-{slug}-{n}.json"
            write(folder / name, item)
            files.setdefault(kind, name)
    return files


def reduce(args, folder, kept, files, shrinking):
    """Cut the first case of each kind down, and name that file instead. An engine that never ends would take all of its time for every variant."""
    found = [(kind, items) for kind, items in kinds(kept) if "broken: timeout" not in kind[1]]
    for number, (kind, items) in enumerate(found):
        if (seconds := shrinking(len(found) - number)) > 0:
            small = shrink(args, items[0], seconds)
            files[kind] = files[kind].removesuffix(".json") + "-small.json"
            write(folder / files[kind], small)


def write(path, value, mode="x"):
    with path.open(mode) as out:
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
    """(report, the cases that differ). `args.hidden` turns true as soon as a batch had a difference that may not be shown. Then nor may the counts."""
    jobs = [(args, n, min(n + args.batch, args.start + args.cases)) for n in range(args.start, args.start + args.cases, args.batch)]
    generated, count, seen, kept, unreached = 0, Counter(), Counter(), [], 0
    with Pool(args.jobs) as pool:
        # Batches start in order, so those that ran before the time was up are the first ones.
        for part in pool.imap(batch, jobs):
            if part is None:
                break
            generated += part[0]
            count += part[1]
            seen += part[2]
            kept += part[3]
            args.hidden |= part[4]
            unreached += part[5]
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
    if unreached:
        report["unreached"] = unreached
    if kept:
        report["firstDifference"] = kept[0]["case"]["id"]
    if args.coverage:
        report["reached"] = share(seen, args.fork)
    if args.eels:
        sides = {}
        for item in kept:
            sides.setdefault(difference(item), Counter())[" and ".join(item["eelsAgreesWith"]) or "neither"] += 1
        report["eelsAgreesWith"] = sides
        report["eelsSample"] = tally(count, "eels")
    return report, kept


def run(args):
    args.out.mkdir()
    report, kept = fuzz(args)
    write(args.out / "summary.json", report)
    files = save(args.out, kept, args.keep)
    reduce(args, args.out, kept, files, lambda left: args.shrink)
    print(json.dumps(report, indent=1))
    return int(bool(kept))


def night(args):
    """Every fork for its share of the time. night.json holds the range, the commit, the counts and one small case for each bug of BEVM's own.

    All that it writes or prints can be public. A difference that may not be BEVM's alone only leaves look-privately.json. The counts would show
    its fork, so then every fork has its range alone. `--again` runs the same cases without a limit and shows them all."""
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=STATE, text=True, capture_output=True, check=True).stdout.strip()
    old = {}
    if args.again:
        old = {fork: json.loads(path.read_text()) for fork in generate.FORKS if (path := args.again / f"{fork}.json").exists()}
        require(len({(x["commit"], x["seed"]) for x in old.values()}) == 1, "This is not the folder of one night")
        first = next(iter(old.values()))
        require(first["commit"] == commit, f"That night ran on another commit. First: git checkout {first['commit']}")
        args.seed = first["seed"]
    args.out.mkdir()
    args.public = not args.again
    if args.public:
        # An engine that crashes may print its case.
        sys.stderr = os.fdopen(os.dup(2), "w")
        os.dup2(os.open(os.devnull, os.O_WRONLY), 2)
    try:
        return compare_forks(args, commit, old)
    except Exception as exc:
        if args.hidden:
            raise Stop("The night failed, and before that it hid a difference. See adapters/fuzz/README.md#a-private-look") from None
        if args.public and not isinstance(exc, Uncompared):
            raise Stop(f"{args.fork}: {type(exc).__name__}. Its text may hold a case. To see it: run --fork {args.fork} --seed {args.seed} --batch 50") from None
        raise


def compare_forks(args, commit, old):
    args.known, start, spent = "|".join(re.escape(f"{name}: ") for name in KNOWN), time.monotonic(), 0
    # Osaka and Amsterdam are what a node runs. The 13 others get as much as those two together.
    shares = {fork: 13 if fork in ("Osaka", "Amsterdam") else 2 for fork in generate.FORKS if fork in old or not old}
    result, kept, files = {"commit": commit, "seed": args.seed, "forks": {}, "new": []}, [], {}
    brief = lambda report: {key: report[key] for key in ("commit", "seed", "fork", "generated")}
    try:
        for args.fork, part in shares.items():
            if old:
                args.cases = old[args.fork]["generated"]
            else:
                spent += part
                args.end = start + args.seconds * spent / sum(shares.values())
                # What is under way may take an eighth of the time longer. A fork has at least a minute, for its first batch.
                args.limit = max(args.end + args.seconds / 8, time.monotonic() + 60)
            report, more = fuzz(args)
            result["forks"][args.fork] = report = {"commit": commit, **report}
            # At once, so that a night that fails later still has its range and its cases. The counts come at the end.
            write(args.out / f"{args.fork}.json", brief(report))
            files = save(args.out, more, args.keep, f"{args.fork}-") | files
            kept += more
            for name, key in (("revm", "outcomes"), ("geth", "geth"), ("eels", "eelsSample")):
                if key in report:
                    check_compared(args.fork, name, report[key])
    finally:
        # Last, because the time of the file would name the fork.
        if args.hidden:
            result["forks"] = {fork: brief(report) for fork, report in result["forks"].items()}
            write(args.out / "look-privately.json", {"commit": commit, "seed": args.seed})
        else:
            for fork, report in result["forks"].items():
                write(args.out / f"{fork}.json", report, "w")
    # Cutting down ends when a quarter more than the time to compare is over, however many kinds there are.
    end = start + args.seconds * 1.25 if args.public else math.inf
    reduce(args, args.out, kept, files, lambda left: min(args.shrink, (end - time.monotonic()) / left))
    for kind, items in kinds(kept):
        result["new"].append({"engines": sorted({e for x in items for e in x["engines"]}, key=("revm", "geth", "eels").index), "difference": kind[1],
                              "ours": items[0]["ours"], "transactions": len(items), "forks": sorted({x["case"]["fork"] for x in items}),
                              "first": items[0]["case"]["id"], "file": files[kind]})
    write(args.out / "night.json", result)
    print(json.dumps(result, indent=1))
    return int(bool(kept) or args.hidden)


class Uncompared(Stop):
    """Its text can be public if nothing was hidden."""


def check_compared(fork, name, outcomes):
    """An engine that mostly breaks or says `unsupported` has compared nothing. That is a failed run, neither a clean one nor a difference."""
    total = sum(x["total"] for x in outcomes.values())
    lost = Counter({k: n for k, n in outcomes.get("unsupported", {}).items() if k != "total"})
    lost.update({k: n for k, n in outcomes.get("differs", {}).items() if re.match(r"\w+ (broken|error): ", k)})
    # A few cases of the sample say nothing about the specification as a whole.
    if total > 2 * lost.total() or name == "eels" and total < 10:
        return
    # If nothing at all ran, the cause is the set-up and no case, so it can be named.
    why = f", mostly {lost.most_common(1)[0][0]}" if lost and lost.total() == total else ""
    raise Uncompared(f"{fork}: only {total - lost.total()} of {total} transactions were compared{why}")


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
                print(json.dumps(judged(args, {"file": path.name, "engine": name, "outcome": outcome, "detail": detail, "input": row,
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
    p.set_defaults(limit=math.inf, public=False, hidden=False)
    n.add_argument("--seed", help="Must be new, or the night repeats another one")
    n.add_argument("--seconds", type=float, help="Time to compare. Cutting down takes up to a quarter more")
    n.add_argument("--again", type=Path, metavar="DIR", help="In place of both: repeat the night that wrote DIR and show every difference. The result is private")
    n.add_argument("--cases", type=int, default=1_000_000, help="Most cases for each fork")
    # Small batches, because the time is only looked at between them.
    n.set_defaults(end=None, start=0, faults=0, coverage=None, batch=50, stop=False)
    again = sub.add_parser("replay", parents=[engines])
    again.add_argument("files", type=Path, nargs="+")
    args = p.parse_args()
    if args.action != "replay":
        require(min(args.cases, args.jobs, args.batch, args.keep, args.judge_every) > 0 and 0 <= args.edges <= 1, "Limits must be positive")
    if args.action == "night":
        require(args.again or args.seed and args.seconds, "A night needs --seed and --seconds, or --again")
    return {"run": run, "night": night, "replay": replay}[args.action](args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print("ERROR", type(exc).__name__, exc, file=sys.stderr)
        sys.exit(2)
