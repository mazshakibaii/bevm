#!/usr/bin/env python3
"""Run a state engine over the frozen Osaka sample and score every case. See README.md.

Exit 0 when all pass, 1 when any case does not, 2 when inputs or attribution are unsound.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HEX = re.compile(r"0x(?:[0-9a-fA-F]{2})*")
QUANTITY = re.compile(r"0x[0-9a-fA-F]{1,64}")
EXCEPTION = re.compile(r"(?:TransactionException\.)?([A-Za-z][A-Za-z0-9_]*)")
REPLY = {"accepted": {"id", "status", "output", "gasUsed", "success", "logs", "post"},
         **dict.fromkeys(("invalid", "unsupported", "error"), {"id", "status", "reason"})}


class Stop(Exception):
    """The run cannot be scored."""


class Malformed(ValueError):
    pass


def require(ok, message, kind=Stop):
    if not ok:
        raise kind(message)


def pairs(items):
    out = dict(items)
    require(len(out) == len(items), "Duplicate JSON key")
    return out


def parse(text, name):
    rows = {}
    for n, line in enumerate(text.splitlines(), 1):
        try:
            row = json.loads(line, object_pairs_hook=pairs)
        except (ValueError, RecursionError) as exc:
            raise Stop(f"{name} line {n}: {exc}") from None
        require(isinstance(row, dict) and isinstance(row.get("id"), str), f"{name} line {n} has no id")
        require(row["id"] not in rows, f"{name} repeats id {row['id']}")
        rows[row["id"]] = row
    return rows


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def well(ok, message):
    require(ok, message, Malformed)


def fields(value, names, where):
    well(isinstance(value, dict) and set(value) == set(names), f"{where} fields")


def data(value, where, size=None):
    well(isinstance(value, str) and HEX.fullmatch(value), f"{where} is not hex bytes")
    well(size is None or len(value) == 2 + 2 * size, f"{where} length")
    return value.lower()


def quantity(value, where, bits=256):
    well(isinstance(value, str) and QUANTITY.fullmatch(value), f"{where} is not a hex quantity")
    number = int(value, 16)
    well(number < 1 << bits, f"{where} is too large")
    text = f"{number:x}"
    return "0x" + "0" * (len(text) % 2) + text


def allocation(value):
    """One spelling per state: lower case, whole bytes, no zero-valued slots."""
    well(isinstance(value, dict), "post is not an object")
    out = {}
    for address, account in value.items():
        address = data(address, "address", 20)
        well(address not in out, "address repeated in another case")
        fields(account, ("nonce", "balance", "code", "storage"), "account")
        well(isinstance(account["storage"], dict), "storage is not an object")
        slots = {}
        for key, word in account["storage"].items():
            key = quantity(key, "storage key")
            well(key not in slots, "storage key repeated")
            slots[key] = quantity(word, "storage value")
        out[address] = {"nonce": quantity(account["nonce"], "nonce", 64), "balance": quantity(account["balance"], "balance"),
                        "code": data(account["code"], "code"), "storage": {k: v for k, v in slots.items() if v != "0x00"}}
    return out


def log_list(value):
    well(isinstance(value, list), "logs is not a list")
    out = []
    for log in value:
        fields(log, ("address", "topics", "data"), "log")
        well(isinstance(log["topics"], list) and len(log["topics"]) <= 4, "topics")
        out.append({"address": data(log["address"], "log address", 20),
                    "topics": [data(t, "topic", 32) for t in log["topics"]], "data": data(log["data"], "log data")})
    return out


def check_reply(row):
    status = row.get("status")
    well(isinstance(status, str) and status in REPLY, "unknown status")
    fields(row, REPLY[status], "reply")
    if status != "accepted":
        well(isinstance(row["reason"], str) and row["reason"].strip(), "reason is empty")
        return row
    data(row["output"], "output")
    well(type(row["gasUsed"]) is int and row["gasUsed"] >= 0, "gasUsed is not a number")
    well(type(row["success"]) is bool, "success is not a boolean")
    return {**row, "logs": log_list(row["logs"]), "post": allocation(row["post"])}


def execute(command, rows, timeout):
    text = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    try:
        done = subprocess.run(shlex.split(command), input=text.encode(), stdout=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", f"no result within {timeout} s"
    except OSError as exc:
        raise Stop(f"Cannot start {command}: {exc}") from None
    if done.returncode:
        return "crash", f"exit status {done.returncode}"
    try:
        return "ok", done.stdout.decode()
    except UnicodeDecodeError:
        raise Stop(f"{command} wrote invalid UTF-8") from None


def hashes(command, rows, timeout):
    """Return {id: (stateRoot, logsHash)}. A partial answer stops the run."""
    if not rows:
        return {}
    state, text = execute(command, [{k: r[k] for k in ("id", "post", "logs")} for r in rows], timeout)
    require(state == "ok", f"Root program {state}: {text}")
    found = parse(text, "root program")
    require(set(found) == {r["id"] for r in rows}, "Root program answered for other ids")
    try:
        for row in found.values():
            fields(row, ("id", "stateRoot", "logsHash"), "root reply")
        return {i: (data(r["stateRoot"], "stateRoot", 32), data(r["logsHash"], "logsHash", 32)) for i, r in found.items()}
    except Malformed as exc:
        raise Stop(f"Root program: {exc}") from None


def rejection(reply, expected, reasons):
    mapped = {name for pattern, name in reasons.items() if re.fullmatch(pattern, reply["reason"])}
    require(len(mapped) < 2, f"Reason table is ambiguous for {reply['reason']}")
    match = EXCEPTION.match(reply["reason"])
    name = mapped.pop() if mapped else match and match[1]
    if name in expected:
        return None
    # EELS names are upper case. Anything else is an engine's own wording that no table entry explains.
    return "wrong-exception" if name and re.fullmatch(r"[A-Z0-9_]*_[A-Z0-9_]*", name) else "unclassified-rejection"


def judge(reply, want, found, checked, reasons):
    """Return status, class and an actual/expected pair for one well-formed reply."""
    status = reply["status"]
    if status == "unsupported":
        return "unsupported", "unsupported", reply["reason"], None
    if status == "error":
        return "error", "engine-error", reply["reason"], None
    if status == "invalid":
        if want["exception"] is None:
            return "fail", "rejected-valid", reply["reason"], "accepted"
        failure = rejection(reply, want["exception"], reasons)
        return ("fail" if failure else "pass"), failure, reply["reason"], want["exception"]
    if want["exception"] is not None:
        return "fail", "accepted-invalid", "accepted", want["exception"]
    # Receipts before Byzantium have no status, so the fixtures say nothing about success.
    success = reply["success"] if want["success"] is None else want["success"]
    for name, actual, expected in (("success", reply["success"], success),
                                   ("gas-used", reply["gasUsed"], want["gasUsed"]),
                                   ("logs", (reply["logs"], found[1]), (log_list(want["logs"]), want["logsHash"])),
                                   ("state-root", found[0], want["stateRoot"]),
                                   ("post", reply["post"], allocation(want["post"])),
                                   ("check-roots", checked, found)):
        if actual != expected:
            return "fail", name, actual, expected
    return "pass", None, None, None


def load(folder, manifest):
    rows = parse_manifest(manifest)
    inputs, oracle = (parse((folder / f"{n}.jsonl").read_text(), n) for n in ("inputs", "oracle"))
    require(set(inputs) == set(oracle) == set(rows), "Inputs, oracle and manifest cover different cases")
    for i, row in rows.items():
        require(digest(inputs[i]) == row["inputSha256"], f"Input differs from the manifest: {i}")
        require(digest(oracle[i]) == row["oracleSha256"], f"Oracle differs from the manifest: {i}")
    return rows, inputs, oracle


def parse_manifest(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    out = {r["caseId"]: r for r in rows}
    require(rows and len(out) == len(rows), "Manifest is empty or repeats a case")
    return out


def run(args):
    rows, inputs, oracle = load(args.folder, args.manifest)
    reasons = json.loads(args.reasons.read_text()) if args.reasons else {}
    canonical = [{"id": i, "post": allocation(o["post"]), "logs": log_list(o["logs"])} for i, o in oracle.items()]
    for i, pair in hashes(args.roots, canonical, args.timeout).items():
        require(pair == (oracle[i]["stateRoot"], oracle[i]["logsHash"]), f"--roots disagrees with EELS on {i}")
    state, text = execute(args.engine, inputs.values(), args.timeout)
    results, replies = {}, {}
    if state != "ok":
        results = {i: (state, "engine-" + state, text, None) for i in rows}
    else:
        answered = parse(text, "engine")
        require(set(answered) <= set(rows), "Engine answered for an unknown id")
        for i in rows:
            if i not in answered:
                results[i] = "error", "missing", None, None
                continue
            try:
                replies[i] = check_reply(answered[i])
            except Malformed as exc:
                results[i] = "error", "malformed", str(exc), None
        done = [r for r in replies.values() if r["status"] == "accepted"]
        found = hashes(args.roots, done, args.timeout)
        checked = hashes(args.check_roots, done, args.timeout) if args.check_roots else found
        for i, reply in replies.items():
            results[i] = judge(reply, oracle[i], found.get(i), checked.get(i), reasons)
    with args.out.open("x") as out:
        for i, row in rows.items():
            status, failure, actual, expected = results[i]
            record = {"key": row["key"], "caseId": i, "status": status}
            if status != "pass":
                record.update({"class": failure, "actual": actual, "expected": expected})
            out.write(json.dumps(record) + "\n")
    passed = sum(r[0] == "pass" for r in results.values())
    print(f"{passed}/{len(rows)} pass")
    for i, (status, failure, *_) in results.items():
        if status != "pass":
            print(f"{status} {failure} {rows[i].get('id', i)}")
    return 0 if passed == len(rows) else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path, help="Directory with inputs.jsonl and oracle.jsonl")
    p.add_argument("--manifest", type=Path, default=ROOT / "evidence/state-baseline/manifest.jsonl")
    p.add_argument("--engine", required=True, help="Command that reads cases and writes replies")
    p.add_argument("--roots", required=True, help="Reference root command, checked against EELS first")
    p.add_argument("--check-roots", help="Second root command, for example the Blood one")
    p.add_argument("--reasons", type=Path, help="JSON object from regular expressions for a whole reason to EELS exception names")
    p.add_argument("--timeout", type=float, default=60)
    p.add_argument("--out", type=Path, required=True, help="New results file")
    return run(p.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
