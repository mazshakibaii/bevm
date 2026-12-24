"""Finite single-ledger DvP illustration. No node, proof, legal or live asset semantics."""
from dataclasses import dataclass, replace
from itertools import product


@dataclass(frozen=True)
class State:
    height: int = 0
    seller_units: int = 100
    buyer_units: int = 0
    buyer_pence: int = 100000
    seller_pence: int = 0
    receipts: tuple = ()


@dataclass(frozen=True)
class Intent:
    key: str
    units: int = 100
    unit_pence: int = 1000
    domain: str = "pilot"
    policy: int = 1
    expires: int = 20


def apply(current, parent, cmd, *, now=10, allowed=True, fault=""):
    """'parent' models an expected canonical version. A real host also binds the parent root."""
    prior = dict(current.receipts).get(cmd.key)
    if prior:
        return current, "duplicate" if prior == cmd else "id-conflict"
    if current.height != parent:
        return current, "stale"
    if cmd.domain != "pilot" or cmd.policy != 1 or not allowed or now >= cmd.expires:
        return current, "unauthorised"
    if cmd.units <= 0 or cmd.unit_pence <= 0 or cmd.units > current.seller_units:
        return current, "invalid"
    stage = replace(current, seller_units=current.seller_units-cmd.units,
                    buyer_units=current.buyer_units+cmd.units)
    price = cmd.units*cmd.unit_pence
    if fault == "between" or price > current.buyer_pence:
        return current, "aborted"
    stage = replace(stage, buyer_pence=current.buyer_pence-price,
                    seller_pence=current.seller_pence+price,
                    height=parent+1, receipts=current.receipts+((cmd.key, cmd),))
    return stage, "reply-lost" if fault == "after" else "committed"


def invariant(s):
    assert min(s.seller_units, s.buyer_units, s.buyer_pence, s.seller_pence) >= 0
    assert s.buyer_units + s.seller_units == 100
    assert s.seller_pence + s.buyer_pence == 100000
    assert s.height == len(dict(s.receipts)) == len(s.receipts)
    assert s.buyer_units == sum(c.units for _, c in s.receipts)
    assert s.seller_pence == sum(c.units*c.unit_pence for _, c in s.receipts)


def explore():
    if not __debug__:
        raise RuntimeError("Run without -O so invariants are checked")
    p = State()
    a, b = Intent("A"), Intent("B")
    a1, b1 = [apply(p, 0, cmd)[0] for cmd in (a, b)]
    assert a1.height == b1.height == 1 and a1 != b1
    assert apply(a1, 0, b) == (a1, "stale") and apply(b1, 0, a) == (b1, "stale")
    controls = [(a, {}), (b, {}), (replace(a, units=40), {}),
                (replace(a, domain="foreign"), {}), (replace(a, policy=2), {}),
                (a, {"now":20}), (a, {"allowed":False}), (a, {"fault":"between"}),
                (a, {"fault":"after"}), (replace(b, unit_pence=1001), {})]
    count = 0
    for trace in product(controls, repeat=4):
        state = p
        for cmd, kwargs in trace:
            nxt, status = apply(state, state.height, cmd, **kwargs)
            invariant(nxt)
            if status in {"committed", "reply-lost"}:
                assert nxt.height == state.height + 1
                assert apply(nxt, state.height, cmd) == (nxt, "duplicate")
            else:
                assert nxt == state
            state = nxt
        count += 1
    return count


if __name__ == "__main__":
    print("Two valid successors from one parent. The version check admits only the first.")
    print(explore(), "length-four traces checked in the toy model only.")
