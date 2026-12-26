#!/usr/bin/env python3
"""Judge a transaction decoder against the frozen Osaka transaction_test rows.

The decoder sees only {"txbytes": "0x..."}. Hashes, signature checks and sender recovery happen here, with pinned
libraries, and only after the decoder reports a successful decode. Each result names the stage that decided it.
Reuse inspect(txbytes, decoded), or tx_hash and recover_sender, for signed-transfer work.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from eth_hash.auto import keccak
from eth_keys import KeyAPI
from eth_keys.backends import NativeECCBackend
from eth_keys.exceptions import BadSignature, ValidationError
import rlp

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "evidence/S02"
WORKERS = min(4, os.cpu_count() or 1)
KEYS = KeyAPI(NativeECCBackend)
CHAIN_ID = 1
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
ERROR = re.compile(r"TransactionException\.[A-Z0-9_]+")
HEX = re.compile(r"0x(?:[0-9a-f]{2})*")
CALL = ("gasLimit", "to", "value", "data")
FEES = ("maxPriorityFeePerGas", "maxFeePerGas")
SIGNATURE = ("v", "r", "s")
LAYOUT = {
    0: ("nonce", "gasPrice", *CALL, *SIGNATURE),
    1: ("chainId", "nonce", "gasPrice", *CALL, "accessList", *SIGNATURE),
    2: ("chainId", "nonce", *FEES, *CALL, "accessList", *SIGNATURE),
    3: ("chainId", "nonce", *FEES, *CALL, "accessList", "maxFeePerBlobGas", "blobVersionedHashes", *SIGNATURE),
    4: ("chainId", "nonce", *FEES, *CALL, "accessList", "authorizationList", *SIGNATURE),
}
REQUIRED = ("nonce", *CALL, *SIGNATURE)


class Protocol(Exception):
    """The decoder broke the interface. This never counts as a rejection."""


class Disagree(Exception):
    """The decoder accepted bytes or reported fields that the RLP library does not."""


class Invalid(Exception):
    """Decoded, but signature validation rejects it. The message is a TransactionException name."""


def number(data):
    return int.from_bytes(data, "big")


def unhex(text):
    return bytes.fromhex(text[2:])


def tx_hash(txbytes):
    return "0x" + keccak(txbytes).hex()


def raw_items(txbytes, kind):
    """Split with the RLP library, independently of the decoder."""
    try:
        items = rlp.decode(txbytes[1:] if kind else txbytes)
    except rlp.exceptions.RLPException as exc:
        raise Disagree(f"RLP library rejects the bytes: {exc}")
    if (kind and txbytes[0] != kind) or not isinstance(items, list) or len(items) != len(LAYOUT[kind]):
        raise Disagree("Type or element count differs from the bytes")
    return items


def signing_payload(txbytes, decoded):
    """Return (message, parity). Legacy uses the decoder's fields, typed uses the original encoded items."""
    v = number(unhex(decoded["v"]))
    if decoded["type"]:
        items = raw_items(txbytes, decoded["type"])
        if number(items[0]) != CHAIN_ID:
            raise Invalid("TransactionException.INVALID_CHAINID")
        if v > 1:
            raise Invalid("TransactionException.INVALID_SIGNATURE_VRS")
        return txbytes[:1] + rlp.encode(items[:-3]), v
    fields = [unhex(decoded[k]) for k in LAYOUT[0][:-3]]
    if v in (27, 28):
        return rlp.encode(fields), v - 27
    # The specification has no chain above 64 bits.
    if not 35 <= v < 35 + 2**65:
        raise Invalid("TransactionException.INVALID_SIGNATURE_VRS")
    chain, parity = divmod(v - 35, 2)
    if chain != CHAIN_ID:
        raise Invalid("TransactionException.INVALID_CHAINID")
    return rlp.encode(fields + [bytes([CHAIN_ID]), b"", b""]), parity


def recover_sender(txbytes, decoded):
    message, parity = signing_payload(txbytes, decoded)
    r, s = number(unhex(decoded["r"])), number(unhex(decoded["s"]))
    if not (0 < r < N and 0 < s <= N // 2):
        raise Invalid("TransactionException.INVALID_SIGNATURE_VRS")
    try:
        key = KEYS.Signature(vrs=(parity, r, s)).recover_public_key_from_msg_hash(keccak(message))
    except (BadSignature, ValidationError):
        raise Invalid("TransactionException.INVALID_SIGNATURE_VRS")
    return key.to_address()


def recover_authority(item):
    """The EIP-7702 signer of one raw tuple from raw_items, or None if execution must skip it for its signature."""
    parity, r, s = map(number, item[3:])
    if parity > 1 or not (0 < r < N and 0 < s <= N // 2):
        return None
    try:
        key = KEYS.Signature(vrs=(parity, r, s)).recover_public_key_from_msg_hash(keccak(b"\x05" + rlp.encode(item[:3])))
    except (BadSignature, ValidationError):
        return None
    return key.to_address()


def check_authorities(items):
    # EIP-7702 static bounds. Other signature faults skip the tuple during execution, and shape is the decoder's job.
    for item in items:
        if not isinstance(item, list) or len(item) != 6 or not all(isinstance(x, bytes) for x in item):
            raise Disagree("Decoder accepted a malformed authorization tuple")
        parity, r, s = map(number, item[3:])
        if parity >= 2**8 or r >= 2**256 or s >= 2**256:
            raise Invalid("TransactionException.TYPE_4_INVALID_AUTHORITY_SIGNATURE")


def intrinsic_gas(decoded, items):
    """Osaka intrinsic gas without the EIP-7623 floor, which is a separate limit on gas used."""
    data = unhex(decoded["data"])
    gas = 21000 + sum(16 if b else 4 for b in data)
    if decoded["to"] == "0x":
        gas += 32000 + 2 * ((len(data) + 31) // 32)
    raw = dict(zip(LAYOUT[decoded["type"]], items))
    gas += sum(2400 + 1900 * len(keys) for _, keys in raw.get("accessList", []))
    return hex(gas + 25000 * len(raw.get("authorizationList", [])))


def expected_list(name, item):
    """The JSON shape core/eth_tx/README.md gives a list field, built from the library's split."""
    text = lambda data: "0x" + data.hex()
    if name == "accessList":
        return [{"address": text(address), "storageKeys": [text(k) for k in keys]} for address, keys in item]
    if name == "blobVersionedHashes":
        return [text(x) for x in item]
    return [dict(zip(("chainId", "address", "nonce", "yParity", "r", "s"), map(text, row))) for row in item]


def inspect(txbytes, decoded):
    """Return hash, sender and intrinsicGas for a checked decode response, or raise Invalid or Disagree."""
    items = raw_items(txbytes, decoded["type"])
    for name, item in zip(LAYOUT[decoded["type"]], items):
        # Every field of the type must be present and match the bytes. An omission fails closed.
        if name not in decoded:
            raise Disagree(f"Field {name} is missing")
        if isinstance(item, bytes) and decoded[name] != "0x" + item.hex():
            raise Disagree(f"Field {name} differs from the bytes")
        if name in REQUIRED and not isinstance(item, bytes):
            raise Disagree(f"Decoder accepted a list as {name}")
    if decoded["type"] == 4:
        check_authorities(items[LAYOUT[4].index("authorizationList")])
    for name, item in zip(LAYOUT[decoded["type"]], items):
        if isinstance(item, list):
            try:
                same = decoded[name] == expected_list(name, item)
            except (TypeError, ValueError, AttributeError):
                same = False
            if not same:
                raise Disagree(f"Field {name} differs from the bytes")
    sender = recover_sender(txbytes, decoded)
    return {"hash": tx_hash(txbytes), "sender": sender, "intrinsicGas": intrinsic_gas(decoded, items)}


def parse(stdout):
    """Check the response against the interface."""
    lines = stdout.splitlines()
    if len(lines) != 1:
        raise Protocol(f"Expected one response line, got {len(lines)}")
    try:
        answer = json.loads(lines[0])
    except ValueError:
        raise Protocol("Response is not JSON")
    status = answer.get("status") if isinstance(answer, dict) else None
    if status == "invalid":
        if not isinstance(answer.get("error"), str) or not ERROR.fullmatch(answer["error"]):
            raise Protocol("Invalid needs exactly one TransactionException name")
    elif status == "unsupported":
        if not isinstance(answer.get("reason"), str) or not answer["reason"]:
            raise Protocol("Unsupported needs a reason")
    elif status == "decoded":
        kind = answer.get("type")
        if type(kind) is not int or kind not in LAYOUT:
            raise Protocol("Unknown decoded type")
        for name in REQUIRED + (("gasPrice",) if kind < 2 else ()):
            if not isinstance(answer.get(name), str) or not HEX.fullmatch(answer[name]):
                raise Protocol(f"Field {name} is not raw lower-case hex")
    else:
        raise Protocol("Unknown status")
    return answer


def observe(command, txbytes, timeout):
    """Run one transaction with no expected value in reach. Return what happened."""
    request = json.dumps({"txbytes": txbytes}) + "\n"
    try:
        done = subprocess.run(command, input=request, text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"outcome": "timeout", "stage": "decoder"}
    except (OSError, UnicodeDecodeError) as exc:
        return {"outcome": "error", "stage": "decoder", "detail": str(exc)}
    if done.returncode:
        return {"outcome": "crash", "stage": "decoder", "detail": f"exit {done.returncode}: {done.stderr[-300:]}"}
    try:
        answer = parse(done.stdout)
    except Protocol as exc:
        return {"outcome": "error", "stage": "decoder", "detail": str(exc)}
    if answer["status"] == "invalid":
        return {"outcome": "invalid", "stage": "decoder", "error": answer["error"]}
    if answer["status"] == "unsupported":
        return {"outcome": "unsupported", "stage": "decoder", "detail": answer["reason"]}
    try:
        return {"outcome": "valid", "stage": "adapter", **inspect(bytes.fromhex(txbytes[2:]), answer)}
    except Invalid as exc:
        return {"outcome": "invalid", "stage": "adapter", "error": str(exc)}
    except Disagree as exc:
        return {"outcome": "disagree", "stage": "adapter", "detail": str(exc)}


def judge(seen, want):
    """Compare an observation with a fixture result. Only here do the two meet."""
    if seen["outcome"] in ("timeout", "crash", "error", "unsupported"):
        return seen["outcome"]
    if "exception" in want:
        # The fixture's intrinsicGas is a 0x00 placeholder on these rows, so there is nothing to compare.
        return "pass" if seen["outcome"] == "invalid" and seen["error"] in want["exception"].split("|") else "fail"
    same = seen["outcome"] == "valid" and all(seen[k] == want[k].lower() for k in ("hash", "sender", "intrinsicGas"))
    return "pass" if same else "fail"


def score(command, results, timeout):
    manifest = EVIDENCE / "osaka-transaction.jsonl"
    cases = []
    for row in map(json.loads, manifest.read_text().splitlines()):
        case = json.loads((EVIDENCE / "fixtures" / row["json_path"]).read_text())[row["id"]]
        cases.append((row, case["txbytes"], case["result"][row["fork"]]))
    with ThreadPoolExecutor(WORKERS) as pool:
        observed = list(pool.map(lambda case: observe(command, case[1], timeout), cases))
    rows = []
    for (row, _, want), seen in zip(cases, observed, strict=True):
        rows.append({"key": row["key"], "status": judge(seen, want), "id": row["id"], "expected": want, "seen": seen})
        if rows[-1]["status"] != "pass":
            print(rows[-1]["status"].upper(), row["id"].split("::")[-1], json.dumps(seen))
    results.write_text("".join(json.dumps(r) + "\n" for r in rows))
    sys.stdout.flush()
    gate = [sys.executable, "-B", ROOT / "tools/repro/gate.py", "score", manifest, EVIDENCE / "fixtures", results]
    return subprocess.run(gate).returncode


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("score", "inspect"), help="inspect observes JSONL {txbytes} rows from stdin")
    p.add_argument("--results", type=Path)
    p.add_argument("--timeout", type=float, default=10, help="Seconds per transaction")
    p.add_argument("command", nargs="+", help="Decoder command after --")
    args = p.parse_args()
    if args.action == "score":
        if not args.results:
            p.error("score needs --results")
        return score(args.command, args.results, args.timeout)
    for line in sys.stdin:
        print(json.dumps(observe(args.command, json.loads(line)["txbytes"], args.timeout)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
