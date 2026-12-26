#!/usr/bin/env python3
"""Join the Blood decoder, sender recovery and the Blood engine into one harness --engine command. See blood.md.

Reads inputs.jsonl on stdin and writes one reply per case, in order. Needs the libraries of adapters/tx/requirements.txt.
A fault in a child program or in the input exits 2 with no replies, so it cannot look like a rejection.
"""
import argparse
import json
from pathlib import Path
import sys

import harness

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tx"))
import oracle

INPUT = {"id", "fork", "env", "pre", "txbytes"}
FORKS = {"Frontier", "Homestead", "TangerineWhistle", "SpuriousDragon", "Byzantium", "ConstantinopleFix", "Istanbul", "Berlin",
         "London", "Paris", "Shanghai", "Cancun", "Prague", "Osaka", "Amsterdam"}
WIDTHS = {"nonce": 8, "gasLimit": 8, "value": 32, "maxFeePerGas": 32, "maxPriorityFeePerGas": 32,
          "maxFeePerBlobGas": 32}
TUPLE_WIDTHS = {"chainId": 32, "nonce": 8}
# The rules without which a transaction has no sender, and what EELS checks before them on every fork before Amsterdam.
SENDER = {"TransactionException.INVALID_CHAINID", "TransactionException.INVALID_SIGNATURE_VRS"}
BEFORE_SENDER = {"INTRINSIC_GAS_TOO_LOW", "INTRINSIC_GAS_BELOW_FLOOR_GAS_COST", "INITCODE_SIZE_EXCEEDED", "GAS_LIMIT_EXCEEDS_MAXIMUM",
                 "NONCE_IS_MAX", "PRIORITY_GREATER_THAN_MAX_FEE_PER_GAS", "GAS_ALLOWANCE_EXCEEDED",
                 "TYPE_3_TX_MAX_BLOB_GAS_ALLOWANCE_EXCEEDED"}


def child(name, command, rows, timeout):
    if not rows:
        return ""
    state, text = harness.execute(command, rows, timeout)
    harness.require(state == "ok", f"{name} {state}: {text}")
    return text


def read_cases(text):
    cases = list(harness.parse(text, "input").values())
    for row in cases:
        harness.require(set(row) == INPUT, f"Input fields of {row['id']} are {sorted(row)}")
        harness.require(isinstance(row["txbytes"], str) and harness.HEX.fullmatch(row["txbytes"]),
                        f"txbytes of {row['id']} is not hex bytes")
    return cases


def decode(command, cases, timeout):
    lines = child("decoder", command, [{"txbytes": c["txbytes"], "fork": c["fork"]} for c in cases], timeout).splitlines()
    harness.require(len(lines) == len(cases), f"decoder gave {len(lines)} replies for {len(cases)} cases")
    return [oracle.parse(line) for line in lines]


def check_integers(fields, widths):
    for name, width in widths.items():
        raw = oracle.unhex(fields.get(name, "0x"))
        if len(raw) > width or raw[:1] == b"\0":
            raise oracle.Disagree(f"Decoder accepted a bad integer as {name}")


def authorizations(txbytes):
    """The library's split with the signer in place of each signature. "0x" means that execution skips the tuple."""
    rows = []
    for item in oracle.raw_items(txbytes, 4)[oracle.LAYOUT[4].index("authorizationList")]:
        chain, address, nonce = ("0x" + x.hex() for x in item[:3])
        rows.append({"chainId": chain, "address": address, "nonce": nonce, "authority": oracle.recover_authority(item) or "0x"})
    return rows


def engine_tx(decoded, sender, txbytes):
    """Name every field. inspect() has already matched them with the bytes."""
    kind = decoded["type"]
    fees = ("maxFeePerGas", "maxPriorityFeePerGas") if kind >= 2 else ("gasPrice", "gasPrice")
    tx = {"type": kind, "sender": sender, "nonce": decoded["nonce"], "gasLimit": decoded["gasLimit"], "to": decoded["to"],
          "value": decoded["value"], "data": decoded["data"], "maxFeePerGas": decoded[fees[0]],
          "maxPriorityFeePerGas": decoded[fees[1]],
          "accessList": [{"address": a["address"], "storageKeys": a["storageKeys"]} for a in decoded["accessList"]] if kind else []}
    if kind == 3:
        tx |= {k: decoded[k] for k in ("maxFeePerBlobGas", "blobVersionedHashes")}
    if kind == 4:
        tx["authorizationList"] = authorizations(txbytes)
    check_integers(tx, WIDTHS)
    sizes = [(tx["to"], (0, 20))]
    for item in tx["accessList"]:
        sizes += [(item["address"], (20,)), *((key, (32,)) for key in item["storageKeys"])]
    sizes += [(text, (32,)) for text in tx.get("blobVersionedHashes", [])]
    for item in tx.get("authorizationList", []):
        check_integers(item, TUPLE_WIDTHS)
        sizes.append((item["address"], (20,)))
    if any(len(oracle.unhex(text)) not in allowed for text, allowed in sizes):
        raise oracle.Disagree("Decoder accepted an address, storage key or blob hash of the wrong length")
    return tx


def sender(fork, txbytes, decoded):
    """Frontier takes an `s` over half the order. Its low twin with the other parity has the same signer, and inspect() takes that."""
    s = oracle.number(oracle.unhex(decoded["s"]))
    items = oracle.raw_items(txbytes, 0) if decoded["type"] == 0 else []
    if fork == "Frontier" and oracle.N // 2 < s < oracle.N and items and items[-3] in (b"\x1b", b"\x1c"):
        if [decoded[k] for k in oracle.SIGNATURE] != ["0x" + x.hex() for x in items[-3:]]:
            raise oracle.Disagree("Signature differs from the bytes")
        items[-3] = bytes([55 - items[-3][0]])
        items[-1] = (oracle.N - s).to_bytes(32, "big").lstrip(b"\0")
        txbytes = oracle.rlp.encode(items)
        decoded = decoded | {"v": "0x" + items[-3].hex(), "s": "0x" + items[-1].hex()}
    return oracle.inspect(txbytes, decoded)["sender"]


def prepare(case, decoded):
    """Return (reply, None) when the case ends here, or (None or a refusal that the engine may precede, engine input)."""
    stop = lambda status, reason: {"id": case["id"], "status": status, "reason": reason}
    if decoded["status"] == "unsupported":
        return stop("unsupported", decoded["reason"]), None
    # A transaction that only breaks a rule comes with the refusal, because EELS may name a gas or fee fault first.
    refused = stop("invalid", decoded["error"]) if decoded["status"] == "invalid" else None
    if refused and "tx" not in decoded:
        return refused, None
    fields = decoded.get("tx", decoded)
    try:
        txbytes, signer = oracle.unhex(case["txbytes"]), None
        try:
            signer = sender(case["fork"], txbytes, fields)
        except oracle.Invalid as exc:
            # The decoder does no curve arithmetic. It knows better than the library which signatures the fork takes.
            if not refused or refused["reason"] not in SENDER:
                refused = stop("invalid", str(exc))
        if refused and refused["reason"] in SENDER:
            if case["fork"] == "Amsterdam":
                return refused, None
            signer = "0x" + "00" * 20
        tx = engine_tx(fields, signer, txbytes)
    except (oracle.Disagree, oracle.Protocol) as exc:
        return stop("error", f"decoder: {exc}"), None
    return refused, {**{k: case[k] for k in ("id", "fork", "env", "pre")}, "tx": tx}


def first(refused, answer):
    """The refusal that EELS names first. Without a signer the engine's answer only counts for what comes before the signature."""
    unsigned = refused["reason"] in SENDER and answer["status"] != "error"
    if answer["status"] == "unsupported" or unsigned and answer.get("reason") not in BEFORE_SENDER:
        return refused
    return answer


def run(args):
    cases = read_cases(sys.stdin.buffer.read().decode())
    replies = {c["id"]: {"id": c["id"], "status": "unsupported", "reason": "fork is not supported"} for c in cases}
    known = [c for c in cases if c["fork"] in FORKS]
    requests, refusals = [], {}
    for case, decoded in zip(known, decode(args.decoder, known, args.timeout), strict=True):
        reply, request = prepare(case, decoded)
        replies[case["id"]] = reply
        if request:
            requests.append(request)
            refusals[case["id"]] = reply
    answers = harness.parse(child("engine", args.engine, requests, args.timeout), "engine")
    harness.require(list(answers) == [r["id"] for r in requests], "engine ids are missing, extra or out of order")
    replies.update({i: first(refusals[i], answer) if refusals[i] else answer for i, answer in answers.items()})
    sys.stdout.write("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in replies.values()))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--decoder", required=True, help="Command built from eth_tx_cli.cli.main")
    p.add_argument("--engine", required=True, help="Command built from bevm_tx.cli.main")
    p.add_argument("--timeout", type=float, default=25, help="Seconds for each program. Keep twice this under the harness limit")
    return run(p.parse_args())


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (harness.Stop, oracle.Protocol, ValueError, TypeError, KeyError, OSError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
