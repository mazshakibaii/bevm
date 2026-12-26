#!/usr/bin/env python3
"""Answer the precompile requests of the Blood engine with an outside backend. A drop-in for blood.py's --engine.

Reads engine cases on stdin and writes one reply per case, in order. A case that asks for a precompile runs again
from its own prestate with every answer so far. Without --backend the engine runs without --native.
A fault in a child program exits 2 with no replies, so it cannot look like an Ethereum result.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import shlex
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "state"))
import harness
from harness import require

# The engine's own limit, NATIVE_ANSWER_LIMIT in core/bevm/native_calls.blood. A lower one here refuses cases the engine can finish.
ANSWERS = 1024
# One round is one engine run. The last one only uses answers.
ROUNDS = ANSWERS + 1
MAX_INPUT = 4 << 20
MAX_GAS = (1 << 64) - 1  # NATIVE_UNPRICED in core/bevm/native_prices.blood
MAX_CASE = 64 << 20


def lines(rows):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)


def size(text):
    return (len(text) - 2) // 2


class Bridge:
    def __init__(self, args):
        self.args, self.deadline = args, time.monotonic() + args.timeout
        # Backend replies by (address, gas, input). Precompiles are pure, so one reply serves every case.
        self.known = {}
        self.requests, self.hits = Counter(), 0

    def child(self, name, command, rows):
        """Return the replies to `rows`. All children share one deadline."""
        left = self.deadline - time.monotonic()
        require(left > 0, f"{name} timeout: no time left")
        state, text = harness.execute(command, rows, left)
        require(state == "ok", f"{name} {state}: {text}")
        replies = harness.parse(text, name)
        require(list(replies) == [r["id"] for r in rows], f"{name} ids are missing, extra or out of order")
        return list(replies.values())

    def ask(self, wanted):
        """Send each new request once and remember its reply."""
        new = [key for key in dict.fromkeys(wanted) if key not in self.known]
        self.hits += len(wanted) - len(new)
        if not new:
            return
        self.requests.update(key[0] for key in new)
        rows = [{"id": str(n), "address": a, "gas": g, "input": i} for n, (a, g, i) in enumerate(new)]
        for key, reply in zip(new, self.child("backend", self.args.backend, rows), strict=True):
            self.known[key] = outcome(reply, key[1])

    def run(self, cases):
        """Return the final replies by id and the number of rounds each case took."""
        final, took = {}, {}
        waiting = {c["id"]: {"id": c["id"], "natives": [], "case": c} for c in cases}
        answered = {i: {} for i in waiting}
        for number in range(1, ROUNDS + 1):
            if not waiting:
                break
            pending = {}
            for reply in self.child("engine", self.args.engine, list(waiting.values())):
                i = reply["id"]
                took[i] = number
                if reply.get("status") != "pending":
                    require(reply.get("status") in harness.REPLY, f"engine gave {i} an unknown status")
                    final[i] = reply
                    continue
                pending[i] = request(reply)
                require(pending[i] not in answered[i], f"engine asked again for an answered request of {i}")
            if number == ROUNDS:
                final.update((i, stopped(i, "unsupported", "precompile rounds")) for i in pending)
                break
            self.ask(list(pending.values()))
            for i, key in pending.items():
                status, value = self.known[key]
                if status != "answer":
                    final[i] = stopped(i, status, f"precompile backend: {value}")
                    continue
                answered[i][key] = size(key[2]) + size(value.get("output", "0x"))
                if sum(answered[i].values()) > MAX_CASE:
                    final[i] = stopped(i, "unsupported", "precompile bytes")
                    continue
                waiting[i]["natives"].append({"address": key[0], "gas": key[1], "input": key[2], "result": value})
            waiting = {i: waiting[i] for i in pending if i not in final}
        return final, took


def stopped(i, status, reason):
    return {"id": i, "status": status, "reason": reason}


def request(reply):
    """The checked (address, gas, input) of a pending reply. The engine never asks beyond a limit."""
    harness.fields(reply, ("id", "status", "request"), "pending reply")
    want = reply["request"]
    harness.fields(want, ("address", "gas", "input"), "request")
    require(type(want["gas"]) is int and 0 <= want["gas"] <= MAX_GAS, "request gas")
    data = harness.data(want["input"], "request input")
    require(size(data) <= MAX_INPUT, "request input is too long")
    return harness.data(want["address"], "request address", 20), want["gas"], data


def outcome(reply, gas):
    """("answer", engine result) or (reply status, reason)."""
    status = reply.get("status")
    if status == "done":
        harness.fields(reply, ("id", "status", "gasUsed", "output"), "backend reply")
        require(type(reply["gasUsed"]) is int and 0 <= reply["gasUsed"] <= gas, "backend gasUsed")
        return "answer", {"status": "done", "gasUsed": reply["gasUsed"], "output": harness.data(reply["output"], "backend output")}
    require(status in ("halted", "unsupported", "error"), "backend gave an unknown status")
    harness.fields(reply, ("id", "status", "reason"), "backend reply")
    require(isinstance(reply["reason"], str) and reply["reason"].strip(), "backend reason is empty")
    return ("answer", {"status": "halted"}) if status == "halted" else (status, reply["reason"])


def run(args):
    require(args.timeout > 0, "--timeout must be positive")
    start = time.monotonic()
    cases = list(harness.parse(sys.stdin.buffer.read().decode(), "input").values())
    bridge = Bridge(args)
    if args.backend:
        final, took = bridge.run(cases)
    else:
        args.engine = shlex.join(word for word in shlex.split(args.engine) if word != "--native")
        replies = bridge.child("engine", args.engine, cases) if cases else []
        final, took = {r["id"]: r for r in replies}, {c["id"]: 1 for c in cases}
    require(set(final) == {c["id"] for c in cases}, "Lost a case")
    if args.stats:
        stats = {"cases": len(cases), "rounds": max(took.values(), default=0),
                 "casesByRounds": dict(sorted(Counter(took.values()).items())), "requests": dict(sorted(bridge.requests.items())),
                 "dedupeHits": bridge.hits, "seconds": round(time.monotonic() - start, 3)}
        # One short append, so concurrent batches can share the file.
        with args.stats.open("a") as out:
            out.write(lines([stats]))
    sys.stdout.write(lines(final[c["id"]] for c in cases))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True, help='Command built from bevm_tx.cli.main, with its switch: "bevm-tx --native"')
    p.add_argument("--backend", help="Command built from adapters/precompile")
    p.add_argument("--timeout", type=float, default=55, help="Seconds for all rounds. Keep it under blood.py's --timeout")
    p.add_argument("--stats", type=Path, help="Append one JSON line of counts for this process")
    return run(p.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (harness.Stop, ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
