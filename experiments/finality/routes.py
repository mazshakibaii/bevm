"""PROTOTYPE, throwaway. S07 question: which rule stops two valid successors of one parent both
becoming final on each settlement route, and what breaks when that rule or its trust assumption goes?

Each route is a tiny pure state machine, explored to closure. Nothing here is a network, a
consensus implementation, a cryptographic proof or a Canton node. `transition_valid` is a labelled
STUB: it re-executes the frozen toy model where a real route would verify a proof.
"""
from collections import deque, namedtuple
from dataclasses import dataclass
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "parity/tools"))
from settlement_model import Intent, State, apply  # frozen kit, read only

Proposal = namedtuple("Proposal", "intent parent_root index post_root")
Result = namedtuple("Result", "states steps violation")


@dataclass(frozen=True)
class Route:
    init: tuple
    events: tuple
    step: object    # (state, event) -> state, returning the same state when refused
    final: object   # state -> set of proposal IDs an observer has been told are final
    canon: object   # state -> set of proposal IDs in the authoritative history


def root(state):
    return hashlib.sha256(repr(state).encode()).hexdigest()


def execute(parent, intent):
    return apply(parent, parent.height, intent)[0]


PARENT = State()
PROPOSALS = {k: Proposal(Intent(k), root(PARENT), 1, root(execute(PARENT, Intent(k)))) for k in "AB"}


def eligible(intent, *, now=10, revoked=False):
    """Narrow statement about holder, policy and time. Says nothing about balances or order."""
    return intent.domain == "pilot" and intent.policy == 1 and now < intent.expires and not revoked


def transition_valid(parent, p):
    """STUB for a validity proof: prior root + inputs -> new root. Not told of any rival proposal."""
    post = execute(parent, p.intent)
    return post != parent and (p.parent_root, p.index, p.post_root) == (root(parent), parent.height+1, root(post))


def explore(route):
    """Breadth first to closure. Returns the shortest violating trace, if any.
    "final reversed" can only fire for anchored(). Every other route uses one predicate for both
    `final` and `canon`, so there the check is vacuous."""
    seen, queue, steps = {route.init}, deque([(route.init, ())]), 0
    while queue:
        state, trace = queue.popleft()
        final = route.final(state)
        if {"A", "B"} <= final:
            return Result(len(seen), steps, ("both final", trace))
        if not final <= route.canon(state):
            return Result(len(seen), steps, ("final reversed", trace))
        for event in route.events:
            steps += 1
            nxt = route.step(state, event)
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, trace + (event,)))
    return Result(len(seen), steps, None)


def run(route, *trace):
    state = route.init
    for event in trace:
        state = route.step(state, event)
    return state


# 1. Fenced writer. State: epoch, durable log, each writer's cached log, writers up.
def fenced(*, fence=True, parent_check=True):
    def step(s, e):
        epoch, log, cache, up = s
        kind, *arg = e
        if kind == "crash":
            return epoch, log, cache, up - {arg[0]}
        if kind == "failover":      # W2 takes the next epoch from a snapshot that may lag the log
            return 2, log, cache, up | {2}
        if kind == "restore":       # W2 replays the durable log
            return epoch, log, (cache[0], log), up
        w, p = arg                  # append
        stale = fence and w != epoch
        spent = log if parent_check else cache[w-1]
        if w not in up or stale or spent:
            return s
        log += (p,)
        return epoch, log, (log, cache[1]) if w == 1 else (cache[0], log), up
    events = tuple(("append", w, p) for w in (1, 2) for p in "AB") + (("crash", 1), ("failover",), ("restore",))
    return Route((1, (), ((), ()), frozenset({1})), events, step, lambda s: set(s[1]), lambda s: set(s[1]))


# 2-4. Ethereum, validity rollup, validium: a contract on a forking base chain.
def anchored(*, guard=True, proofs=False, byzantine=1, release="finalised"):
    """Two competing blocks, four equal stakes. An honest stake votes for one block. `proofs` adds
    the batch checks shared by rollup and validium: stub proof and data evidence (blob or committee)."""
    honest = 4 - byzantine

    def finalised(votes):
        return [f for f in (0, 1) if 3 * len({v for v, g in votes if g == f}) >= 2 * 4]

    def step(s, e):
        blocks, head, votes, told = s
        kind, *arg = e
        if kind == "head":
            return s if finalised(votes) and arg[0] not in finalised(votes) else (blocks, arg[0], votes, told)
        if kind == "vote":
            v, f = arg
            return s if v < honest and any(v == w for w, _ in votes) else (blocks, head, votes | {(v, f)}, told)
        if kind == "observe":
            view = finalised(votes) if release == "finalised" else [head]
            return blocks, head, votes, told | {p for f in view for p in blocks[f]}
        p, f, proof_ok, data_ok = arg   # include
        if any(g == f for _, g in votes) or p in blocks[f]:
            return s                    # block contents are fixed once voted for
        if (guard and blocks[f]) or (proofs and not (proof_ok and data_ok)):
            return s                    # contract reverts: stale parent, bad proof or missing data
        return tuple(b + (p,) if i == f else b for i, b in enumerate(blocks)), head, votes, told

    def canon(s):
        return {p for f in (finalised(s[2]) or [s[1]]) for p in s[0][f]}
    flags = [(x, y) for x in (True, False) for y in (True, False)] if proofs else [(True, True)]
    events = tuple(("include", p, f, *ok) for p in "AB" for f in (0, 1) for ok in flags)
    events += tuple(("vote", v, f) for v in range(4) for f in (0, 1)) + (("head", 0), ("head", 1), ("observe",))
    return Route((((), ()), 0, frozenset(), frozenset()), events, step, lambda s: set(s[3]), canon)


# 5. Consortium BFT, one height. Rounds, locks, proposers and networking are abstracted away.
def bft(*, byzantine=1):
    def step(s, e):
        _, v, p = e
        return s if v < 4 - byzantine and any(v == w for w, _ in s) else s | {(v, p)}

    def decided(s):
        return {p for p in "AB" if 3 * len({v for v, q in s if q == p}) > 2 * 4}
    return Route(frozenset(), tuple(("vote", v, p) for v in range(4) for p in "AB"), step, decided, decided)


# 6. Canton. Sequencer orders requests, participants confirm their own view, mediator gives a verdict.
# Assumed signatories of the two holdings. A and B consume both, so both legs are contested.
LEGS = {"TEST": ("Sam", "TEST registrar"), "GBP": ("Bea", "Cash issuer")}
CONFIRMERS = LEGS["TEST"] + LEGS["GBP"]


def verdicts(s):
    return dict(sorted(s[2]))


def canton(*, byzantine=frozenset(), contested=("TEST", "GBP")):
    """`contested` names the holdings the rivals share. Signatories of any other holding see no conflict."""
    sees_conflict = {c for leg in contested for c in LEGS[leg]}

    def step(s, e):
        order, answers, results, up = s
        kind, *arg = e
        if kind == "sequencer down":
            return order, answers, results, False
        if kind == "sequencer up":
            return order, answers, results, True
        p, done = arg[-1], dict(results)
        if not up or (kind == "sequence") == (p in order) or p in done:
            return s
        if kind == "sequence":
            return order + (p,), answers, results, up
        if kind == "deadline":
            return order, answers, results | {(p, "rejected")}, up
        who = arg[0]
        if any((who, p) == a[:2] for a in answers):
            return s
        earlier = order[:order.index(p)]
        ok = who in byzantine or who not in sees_conflict or all(done.get(q) == "rejected" for q in earlier)
        answers |= {(who, p, ok)}
        if not ok:
            results |= {(p, "rejected")}
        elif all((c, p, True) in answers for c in CONFIRMERS):
            results |= {(p, "committed")}
        return order, answers, results, up

    def committed(s):
        return {p for p, v in s[2] if v == "committed"}
    events = tuple(("sequence", p) for p in "AB") + tuple(("respond", c, p) for c in CONFIRMERS for p in "AB")
    events += tuple(("deadline", p) for p in "AB") + (("sequencer down",), ("sequencer up",))
    return Route(((), frozenset(), frozenset(), True), events, step, committed, committed)


# External cash. "A": Sam receives the pence. "B": Sam gets the units back. Both must never hold.
# S01 trade step 4: both issuers reconcile before the lock is released. Delivery uses the same rule.
# State: bank outcome, outcome confirmed by the cash issuer, lock confirmed by the TEST registrar, expired, lock.
def cash(*, timeout_releases=False):
    def step(s, e):
        bank, known, registrar, expired, lock = s
        if e == "lock expires":
            return bank, known, registrar, True, lock
        if e in ("bank settles", "bank fails"):
            return (e.split()[1], known, registrar, expired, lock) if bank == "pending" else s
        if e == "cash issuer reconciles":
            return bank, bank, registrar, expired, lock
        if e == "TEST registrar reconciles":
            return bank, known, True, expired, lock
        if lock != "held":
            return s
        if e == "deliver":
            return (bank, known, registrar, expired, "delivered") if registrar and known == "settles" else s
        may = expired if timeout_releases else registrar and known == "fails"
        return (bank, known, registrar, expired, "released") if may else s

    def final(s):
        return ({"A"} if s[0] == "settles" else set()) | ({"B"} if s[4] == "released" else set())
    events = ("lock expires", "bank settles", "bank fails", "cash issuer reconciles", "TEST registrar reconciles", "deliver", "release")
    return Route(("pending", "pending", False, False, "held"), events, step, final, final)


def reconstruct(accepted_root, copies):
    """Replay each offered log against the canonical commitment. A commitment alone returns None."""
    for log in copies:
        state = PARENT
        for intent in log or ():
            state = execute(state, intent)
        if log and root(state) == accepted_root:
            return state
    return None
