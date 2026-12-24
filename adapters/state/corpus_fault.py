#!/usr/bin/env python3
"""Negative control: run a real engine and spoil its reply for one case.

  --engine "python3 -B adapters/state/corpus_fault.py KIND CASE_ID ENGINE [ARG...]"

KIND is gas, post, logs, status, unsupported, missing or crash. gas, post and logs need an accepted case. root
spoils a state root instead, so wrap the --check-roots command, for example the Blood one. A
scorer that still passes the case is broken. Other batches pass through unchanged.
"""
import json
import subprocess
import sys


def spoil(kind, row):
    if kind == "root":
        return {**row, "stateRoot": f"0x{int(row['stateRoot'], 16) ^ 1:064x}"}
    if kind == "gas":
        return {**row, "gasUsed": row["gasUsed"] + 1}
    if kind == "logs":
        return {**row, "logs": row["logs"] + [{"address": "0x" + "11" * 20, "topics": [], "data": "0x"}]}
    if kind == "post":
        address = min(row["post"])
        account = row["post"][address]
        changed = {**account, "balance": hex(int(account["balance"], 16) ^ 1)}
        return {**row, "post": {**row["post"], address: changed}}
    status = {"status": "invalid", "unsupported": "unsupported"}[kind]
    return {"id": row["id"], "status": status, "reason": "injected fault"}


def main(kind, case, *engine):
    text = sys.stdin.buffer.read()
    if kind == "crash" and any(json.loads(line)["id"] == case for line in text.splitlines()):
        return 70
    done = subprocess.run(engine, input=text, stdout=subprocess.PIPE)
    for line in done.stdout.decode().splitlines():
        row = json.loads(line)
        if row["id"] != case:
            print(line)
        elif kind != "missing":
            print(json.dumps(spoil(kind, row)))
    return done.returncode


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
