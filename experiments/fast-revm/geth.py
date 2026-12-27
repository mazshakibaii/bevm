#!/usr/bin/env python3
"""Run the workloads on Geth and pin what it finds: python3 geth.py ORACLE CASES_DIR > geth.json

ORACLE is the program of ../workloads/oracle. The plain model of ../workloads/fixtures/check.py first works out every output, log,
nonce, balance, fee and slot from the inputs alone, and `expected_gas` the gas. Exits 1 at the first difference.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import run

sys.path.insert(0, str(run.HERE.parent / "workloads/fixtures"))
import check

GAS = json.loads((check.HERE / "gas.json").read_text())


def data_gas(tx):
    """EIP-2028."""
    return sum(16 if b else 4 for b in bytes.fromhex(tx["data"][2:]))


def kind(row):
    """What decides the gas besides call data: the kind of a step and, for a swap, its direction."""
    return row["id"].split("-")[-1], row["tx"]["data"][10:74] if "swap" in row["id"] else ""


def expected_gas(rows, block):
    """The gas of each step of `crowd` or `spread`, from py-evm's for `block`. Each does what a step of the same kind does there, on
    accounts and slots that all exist and that its own transaction meets first, so only the call data can differ."""
    known = {}
    for row, gas in zip(block, GAS["block"], strict=True):
        rest = gas - data_gas(row["tx"])
        run.check(known.setdefault(kind(row), rest) == rest, f"{row['id']}: the gas depends on more than the kind and the call data")
    return [known[kind(row)] + data_gas(row["tx"]) for row in rows]


def load(folder, name):
    return [json.loads(line) for line in (Path(folder) / f"{name}.jsonl").read_text().splitlines()]


def main(oracle, folder):
    pins, block = {}, load(folder, "block")
    for name in run.CASES:
        data, rows = (Path(folder) / f"{name}.jsonl").read_bytes(), load(folder, name)
        said = subprocess.run([oracle], input=data, stdout=subprocess.PIPE, check=True).stdout.splitlines()
        *replies, last = map(json.loads, said)
        for reply in replies:
            del reply["cumulativeGasUsed"], reply["stateRoot"]
        used = check.check(rows, replies, GAS.get(name) or expected_gas(rows, block))
        pins[name] = {"input": hashlib.sha256(data).hexdigest(), **run.found(name, replies),
                      **{k: last[k] for k in ("stateRoot", "receiptsRoot", "witness")}}
        run.check(used == pins[name]["gasUsed"] == last["gasUsed"], f"{name}: the gas totals differ")
        print(f"{name}: {len(rows)} transactions, {used} gas", file=sys.stderr)
    print(json.dumps(pins, indent=1))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: geth.py ORACLE CASES_DIR > geth.json")
    main(*sys.argv[1:])
