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
EMPTY_LIST = "TransactionException.TYPE_4_EMPTY_AUTHORIZATION_LIST"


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


def refusal(txbytes, error):
    """The decoder does no curve arithmetic, and EELS recovers the sender before it looks for an empty list."""
    if error == EMPTY_LIST:
        kind = txbytes[0]
        fields = dict(zip(oracle.LAYOUT[kind], oracle.raw_items(txbytes, kind)))
        oracle.recover_sender(txbytes, {"type": kind, **{k: "0x" + fields[k].hex() for k in oracle.SIGNATURE}})
    return error


def sender(fork, txbytes, decoded):
    """Frontier takes an `s` over half the order. Its low twin with the other parity has the same signer, and inspect() takes that."""
    s = oracle.number(oracle.unhex(decoded["s"]))
    if fork == "Frontier" and s > oracle.N // 2:
        items = oracle.raw_items(txbytes, 0)
        if [decoded[k] for k in oracle.SIGNATURE] != ["0x" + x.hex() for x in items[-3:]]:
            raise oracle.Disagree("Signature differs from the bytes")
        items[-3] = bytes([55 - items[-3][0]])
        items[-1] = (oracle.N - s).to_bytes(32, "big").lstrip(b"\0")
        txbytes = oracle.rlp.encode(items)
        decoded = decoded | {"v": "0x" + items[-3].hex(), "s": "0x" + items[-1].hex()}
    return oracle.inspect(txbytes, decoded)["sender"]


def prepare(case, decoded):
    """Return (reply, None) when the case ends here, or (None, engine input)."""
    stop = lambda status, reason: ({"id": case["id"], "status": status, "reason": reason}, None)
    if decoded["status"] == "invalid":
        try:
            return stop("invalid", refusal(oracle.unhex(case["txbytes"]), decoded["error"]))
        except oracle.Invalid as exc:
            return stop("invalid", str(exc))
        except oracle.Disagree as exc:
            return stop("error", f"decoder: {exc}")
    if decoded["status"] == "unsupported":
        return stop("unsupported", decoded["reason"])
    try:
        txbytes = oracle.unhex(case["txbytes"])
        tx = engine_tx(decoded, sender(case["fork"], txbytes, decoded), txbytes)
    except oracle.Invalid as exc:
        return stop("invalid", str(exc))
    except (oracle.Disagree, oracle.Protocol) as exc:
        return stop("error", f"decoder: {exc}")
    return None, {**{k: case[k] for k in ("id", "fork", "env", "pre")}, "tx": tx}


def run(args):
    cases = read_cases(sys.stdin.buffer.read().decode())
    replies = {c["id"]: {"id": c["id"], "status": "unsupported", "reason": "fork is not supported"} for c in cases}
    known = [c for c in cases if c["fork"] in FORKS]
    requests = []
    for case, decoded in zip(known, decode(args.decoder, known, args.timeout), strict=True):
        reply, request = prepare(case, decoded)
        replies[case["id"]] = reply
        if request:
            requests.append(request)
    answers = harness.parse(child("engine", args.engine, requests, args.timeout), "engine")
    harness.require(list(answers) == [r["id"] for r in requests], "engine ids are missing, extra or out of order")
    replies.update(answers)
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
