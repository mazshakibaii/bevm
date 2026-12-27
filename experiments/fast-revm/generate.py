#!/usr/bin/env python3
"""Write the six workloads: python3 generate.py DIR -> DIR/{eth,transfer,swap,block,crowd,spread}.jsonl

The first four come from ../workloads/fixtures/generate.py, byte for byte. `crowd` and `spread` are the 256 steps of `block` by
people who come once. Stdlib only and deterministic.
"""
import importlib.util
import json
from pathlib import Path
import sys

spec = importlib.util.spec_from_file_location("workload_inputs", Path(__file__).resolve().parents[1] / "workloads/fixtures/generate.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

KINDS = ("transfer", "eth", "transfer", "swap")
PEOPLE = [(base.address(f"sender {n}"), base.address(f"receiver {n}")) for n in range(base.BLOCK_TXS)]


def crowd(name="crowd"):
    """Each step has a sender and a receiver of its own. A swap pays its sender, as in `block`."""
    kinds = [KINDS[n % 4] for n in range(base.BLOCK_TXS)]
    plan = [(kind, a, a if kind == "swap" else b) for kind, (a, b) in zip(kinds, PEOPLE)]
    return list(base.rows(name, plan, [user for pair in PEOPLE for user in pair]))


def spread():
    """`crowd`, where each four steps have a pool and two tokens of their own."""
    rows, pre = crowd("spread"), {}
    shared = (*base.TOKENS, base.POOL)
    for g in range(0, len(rows), 4):
        own = [base.address(f"market {g // 4} {part}") for part in ("token0", "token1", "pool")]
        base.TOKENS, base.POOL = tuple(own[:2]), own[2]
        pre |= base.prestate([user for pair in PEOPLE[g:g + 4] for user in pair])
        for row in rows[g:g + 4]:
            row["tx"]["to"] = dict(zip(shared, own)).get(row["tx"]["to"], row["tx"]["to"])
    base.TOKENS, base.POOL = shared[:2], shared[2]
    rows[0]["pre"] = pre
    return rows


def main(directory):
    base.main(directory)
    for name, rows in (("crowd", crowd()), ("spread", spread())):
        (Path(directory) / f"{name}.jsonl").write_text("".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: generate.py DIR")
    main(sys.argv[1])
