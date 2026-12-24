"""Replay S07: python3 -B experiments/finality/run.py [--write]"""
import json
from pathlib import Path
import sys

import costs
import routes as r

SAFE = {"Fenced writer": r.fenced(), "Existing Ethereum": r.anchored(),
        "Validity rollup and validium contract": r.anchored(proofs=True),
        "Consortium BFT, 1 of 4 Byzantine": r.bft(),
        "Canton, honest confirmers": r.canton(),
        "Canton, only the cash issuer honest": r.canton(byzantine={"Sam", "TEST registrar", "Bea"}),
        "Canton, only units contested, one TEST confirmer Byzantine": r.canton(byzantine={"Sam"}, contested=("TEST",)),
        "External cash, release after both issuers reconcile": r.cash()}
BROKEN = {"Fence without parent check, successor not restored": r.fenced(parent_check=False),
          "Valid proofs, contract without parent check": r.anchored(guard=False, proofs=True),
          "Release at block inclusion": r.anchored(release="head"),
          "Base chain, 2 of 4 stakes equivocate": r.anchored(byzantine=2),
          "BFT, 2 of 4 validators equivocate": r.bft(byzantine=2),
          "Canton, every confirmer on both legs Byzantine": r.canton(byzantine=set(r.CONFIRMERS)),
          "Canton, only units contested, both TEST confirmers Byzantine":
              r.canton(byzantine=set(r.LEGS["TEST"]), contested=("TEST",)),
          "External cash, timeout releases the lock": r.cash(timeout_releases=True)}


def walks():
    """Selected fault traces. Each value is what the model returned, compared in tests by replay."""
    fenced, eth, zk, bft, canton, cash = (r.fenced(), r.anchored(), r.anchored(proofs=True), r.bft(), r.canton(), r.cash())
    log, accepted = (r.PROPOSALS["A"].intent,), r.PROPOSALS["A"].post_root
    recovered = lambda *copies: r.reconstruct(accepted, copies) is not None
    votes = lambda f: tuple(("vote", v, f) for v in range(3))
    batch = lambda p, f, proof=True, data=True: ("include", p, f, proof, data)
    withheld = lambda who: r.verdicts(r.run(
        canton, ("sequence", "A"), *(("respond", c, "A") for c in r.CONFIRMERS if c != who), ("deadline", "A")))
    told = lambda route, *t: sorted(route.final(r.run(route, *t)))
    issuers = ("cash issuer reconciles", "TEST registrar reconciles")
    # Rollup and validium share one contract model, so these walks appear under both.
    shared = {
        "sequencer lost before posting": told(zk, *votes(0), ("observe",)),
        "bad proof posted": told(zk, batch("A", 0, proof=False), *votes(0), ("observe",)),
        "batch A accepted then reorged out before finality":
            told(zk, batch("A", 0), ("observe",), ("head", 1), ("observe",)),
        "batch B finalised on the winning branch":
            told(zk, batch("A", 0), ("head", 1), batch("B", 1), *votes(1), ("observe",))}
    return {
        "Fenced writer": {
            "W1 commits A, crashes, W2 restores then tries B":
                told(fenced, ("append", 1, "A"), ("crash", 1), ("failover",), ("restore",), ("append", 2, "B")),
            "stale W1 tries A after W2 took the epoch": told(fenced, ("failover",), ("append", 1, "A")),
            "disk withheld, off-host log intact": recovered(None, log),
            "disk and off-host log lost": recovered(None, None)},
        "Existing Ethereum": {
            "A included then reorged out before finality":
                told(eth, ("include", "A", 0, True, True), ("observe",), ("head", 1), ("observe",)),
            "B finalised on the winning branch":
                told(eth, ("include", "A", 0, True, True), ("head", 1), ("include", "B", 1, True, True), *votes(1), ("observe",)),
            "only 2 of 4 stakes vote": told(eth, ("include", "A", 0, True, True), *votes(0)[:2], ("observe",)),
            "one node withholds, another serves": recovered(None, log)},
        "Validity rollup": {
            **shared,
            "valid proof posted without data": told(zk, ("include", "A", 0, True, False), *votes(0), ("observe",)),
            "A accepted then valid B offered":
                told(zk, ("include", "A", 0, True, True), ("include", "B", 0, True, True), *votes(0), ("observe",)),
            "blob pruned, own archive kept": recovered(None, log), "blob pruned, no archive": recovered(None)},
        "Validium": {
            **shared,
            "committee refuses to attest": told(zk, ("include", "A", 0, True, False), *votes(0), ("observe",)),
            "final, then every member withholds":
                [told(zk, ("include", "A", 0, True, True), *votes(0), ("observe",)), recovered(None, None, None)],
            "final, then one member serves": recovered(None, None, log)},
        "Consortium BFT": {
            "2 of 4 validators available": told(bft, *(("vote", v, "A") for v in range(2))),
            "third validator returns": told(bft, *(("vote", v, "A") for v in range(3))),
            "validator restores from an honest peer": recovered(None, log)},
        "Canton/Daml": {
            "sequencer lost": r.verdicts(r.run(canton, ("sequencer down",), ("sequence", "A"))),
            "TEST registrar withholds confirmation to the deadline": withheld("TEST registrar"),
            "cash issuer withholds confirmation to the deadline": withheld("Cash issuer"),
            "A then B sequenced, all four confirmers honest":
                r.verdicts(r.run(canton, ("sequence", "A"), ("sequence", "B"), *(("respond", c, p) for p in "AB" for c in r.CONFIRMERS))),
            "observer of both legs keeps history": recovered(None, log),
            "participant beyond sequencer retention, no backup": recovered(None)},
        "External cash on any route": {
            "lock expires while bank pending, then release": r.run(cash, "lock expires", "release"),
            "bank failed, only cash issuer reconciled, then release":
                r.run(cash, "lock expires", "bank fails", issuers[0], "release"),
            "bank failed, only TEST registrar reconciled, then release":
                r.run(cash, "lock expires", "bank fails", issuers[1], "release"),
            "bank failed, both issuers reconciled, then release":
                r.run(cash, "lock expires", "bank fails", *issuers, "release"),
            "bank settled, both issuers reconciled, release refused then delivery made":
                r.run(cash, "lock expires", "bank settles", *issuers, "release", "deliver")}}


def results():
    table = lambda group: {k: r.explore(v)._asdict() for k, v in group.items()}
    p = {k: {"eligible": r.eligible(v.intent), "transition_valid_STUB": r.transition_valid(r.PARENT, v),
             "parent_root": v.parent_root, "index": v.index, "post_root": v.post_root} for k, v in r.PROPOSALS.items()}
    return {"proposals": p, "closed_without_violation": table(SAFE), "ablations": table(BROKEN), "walks": walks(),
            "costs_gbp_per_final_DESK": {s: {k: costs.cost(k, s) for k in costs.FIXED} for s in costs.SCENARIOS},
            "cost_thresholds_DESK": costs.thresholds()}


if __name__ == "__main__":
    text = json.dumps(results(), indent=1) + "\n"
    if "--write" in sys.argv:
        (Path(__file__).resolve().parents[2] / "evidence/S07/results.json").write_text(text)
    print(text, end="")
