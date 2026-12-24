"""PROTOTYPE for S06. Builds synthetic calls, runs the pinned EVM, decodes what it observed. Stdlib only.

  python3 experiments/dvp/harness.py run RUNNER > evidence/S06/traces.json
  python3 experiments/dvp/harness.py show
"""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
COMMITTED = HERE.parents[1] / "evidence/S06/traces.json"

# --- Keccak-256 and ABI words, independent of solc and the EVM ---

def keccak(data):
    mask = (1 << 64) - 1
    rol = lambda v, n: ((v << n) | (v >> (64 - n))) & mask if n else v
    a = [[0] * 5 for _ in range(5)]
    data = bytearray(data) + b"\x01" + b"\0" * (135 - len(data) % 136)
    data[-1] |= 0x80
    for at in range(0, len(data), 136):
        for n in range(17):
            a[n % 5][n // 5] ^= int.from_bytes(data[at + 8*n:at + 8*n + 8], "little")
        r = 1
        for _ in range(24):
            c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
            d = [c[x - 1] ^ rol(c[(x + 1) % 5], 1) for x in range(5)]
            a = [[a[x][y] ^ d[x] for y in range(5)] for x in range(5)]
            x, y, cur = 1, 0, a[1][0]
            for t in range(24):
                x, y = y, (2*x + 3*y) % 5
                cur, a[x][y] = a[x][y], rol(cur, (t + 1) * (t + 2) // 2 % 64)
            a = [[a[x][y] ^ (~a[(x + 1) % 5][y] & a[(x + 2) % 5][y] & mask) for y in range(5)] for x in range(5)]
            for j in range(7):
                r = ((r << 1) ^ ((r >> 7) * 0x71)) % 256
                if r & 2:
                    a[0][0] ^= 1 << ((1 << j) - 1)
    return b"".join(a[n][0].to_bytes(8, "little") for n in range(4))


def word(v):
    if isinstance(v, str) and v.startswith("0x"):
        return bytes.fromhex(v[2:]).rjust(32, b"\0")
    return v.encode().ljust(32, b"\0") if isinstance(v, str) else int(v).to_bytes(32, "big")


def words(*values):
    return b"".join(map(word, values))


def created_by(address, nonce=0):
    """CREATE address for a nonce whose RLP is one byte."""
    assert 0 <= nonce < 128
    return "0x" + keccak(b"\xd6\x94" + bytes.fromhex(address[2:]) + bytes([nonce or 0x80]))[12:].hex()

# --- The S01 synthetic world. Addresses are arbitrary and have no known keys ---

WHO = {name: "0x" + byte * 20 for name, byte in
       {"Registrar": "11", "CashIssuer": "22", "Writer": "33", "Bea": "44", "Sam": "55",
        "Kim": "66", "Observer": "77"}.items()}
TEST, GBP, DVP = (created_by(WHO[n]) for n in ("Registrar", "CashIssuer", "Writer"))
MUTE, MUTE_DVP = created_by(WHO["Kim"]), created_by(WHO["Kim"], 1)  # only deployed in "attempt-mute"
NAMES = {v: k for k, v in {**WHO, "TEST": TEST, "GBP-test": GBP, "DvP": DVP,
                               "Mute": MUTE, "MuteDvP": MUTE_DVP}.items()}

FIELDS = dict(id="I1", match="M1", fill="F1", domain="LAB1", buyer=WHO["Bea"], seller=WHO["Sam"],
              security=TEST, cash=GBP, units=100, unit_pence=1000, parent="P0", policy=1, rules=1, expiry=20)
TUPLE = "(bytes32,bytes32,bytes32,bytes32,address,address,address,address,uint256,uint256,bytes32,uint256,uint256,uint256)"


def instruction(**changes):
    assert changes.keys() <= FIELDS.keys()
    return {**FIELDS, **changes}


def terms(i):
    return "0x" + keccak(words(*i.values())).hex()


def next_head(i, sequence):
    return "0x" + keccak(words(i["parent"], i["id"], terms(i), sequence)).hex()


def data(signature, *args):
    return "0x" + (keccak(signature.encode())[:4] + words(*args)).hex()


def tx(label, who, to, signature, *args, tick=10, **extra):
    return dict(op="tx", label=label, to=to, data=data(signature, *args), tick=tick, **{"from": WHO[who]}, **extra)


def settle(i, entry="settle", who="Writer", at=DVP, **extra):
    return tx(entry, who, at, entry + "(" + TUPLE + ")", *i.values(), **extra)


def grants(i, at=DVP):
    return [tx("grant", who, at, "grant(bytes32,bool)", terms(i), 1) for who in ("Sam", "Bea")]


def fund(units, pence):
    """Issue and approve more so that a control fails for its stated reason only."""
    return [tx("mint", "Registrar", TEST, "mint(address,uint256)", WHO["Sam"], units),
            tx("mint", "CashIssuer", GBP, "mint(address,uint256)", WHO["Bea"], pence)] if units else []


def approve(units, pence):
    return [tx("approve", "Sam", TEST, "approve(address,uint256)", DVP, units),
            tx("approve", "Bea", GBP, "approve(address,uint256)", DVP, pence)]


def freeze(on):
    return tx("freeze", "CashIssuer", GBP, "freeze(address,bool)", WHO["Bea"], on)


def observe(*ids, at=DVP):
    view = lambda label, to, sig, *a: dict(tx(label, "Observer", to, sig, *a), op="view")
    rows = [view(f"{who}.{asset}", at, "balanceOf(address)", WHO[who])
            for who in ("Bea", "Sam", "Kim") for asset, at in (("units", TEST), ("pence", GBP))]
    rows += [view("supply.units", TEST, "totalSupply()"), view("supply.pence", GBP, "totalSupply()"),
             view("allowance.units", TEST, "allowance(address,address)", WHO["Sam"], at),
             view("allowance.pence", GBP, "allowance(address,address)", WHO["Bea"], at),
             view("head", at, "head()"), view("sequence", at, "sequence()")]
    return rows + [view("record." + i, at, "record(bytes32)", i) for i in ids or ("I1",)]


def plan():
    code = json.loads(Path(os.environ.get("DVP_ARTIFACTS", HERE / "artifacts.json")).read_text())["contracts"]
    deploy = lambda label, who, name, *args: dict(op="tx", label=label, tick=0, **{"from": WHO[who]},
        data="0x" + code[name]["bin"] + words(*args).hex())
    setup = [deploy("deploy TEST", "Registrar", "TestAsset", 0), deploy("deploy GBP-test", "CashIssuer", "TestAsset", 2),
             deploy("deploy DvP", "Writer", "Dvp", "LAB1", "P0", TEST, GBP), *fund(100, 100000), *approve(100, 100000)]
    a = instruction()
    b = instruction(id="I2", match="M2", fill="F2")                          # competing successor of P0
    late = instruction(id="I2", match="M2", fill="F2", parent=next_head(a, 1))  # same claim, refreshed parent
    dear = instruction(unit_pence=1001)
    cheap = instruction(unit_pence=900)
    zero = instruction(id=0)
    huge = instruction(units=2**255, unit_pence=2)
    mute = instruction(cash=MUTE)
    refill = instruction(id="I3", parent=next_head(a, 1))                      # new ID, old fill
    see = observe
    return dict(funded={at: str(10**18) for at in WHO.values()}, setup=setup, scenarios={
        "success": [*grants(a), *see(), settle(a), *see()],
        # Second leg fails after delivery ran
        "cash-frozen": [*grants(a), freeze(1), *see(), settle(a), *see()],
        "cash-short": [*approve(100, 10**6), *grants(dear), *see(), settle(dear), *see()],
        "revert-then-retry": [*grants(a), freeze(1), settle(a), freeze(0), settle(a, tick=11), *see()],
        "attempt-frozen": [*grants(a), freeze(1), *see(), settle(a, "attempt"), *see(), freeze(0),
                           settle(a, "attempt", tick=11), settle(a, tick=11), *see()],
        # Authority
        "tick-19": [*grants(a), settle(a, tick=19), *see()],
        "tick-20": [*grants(a), *see(), settle(a, tick=20), *see()],
        "attempt-expired": [*grants(a), settle(a, "attempt", tick=20), *see()],
        "attempt-revoked": [*grants(a), tx("revoke", "Sam", DVP, "grant(bytes32,bool)", terms(a), 0), settle(a, "attempt"), *see()],
        "attempt-short": [*approve(100, 10**6), *grants(dear), settle(dear, "attempt"), *see()],
        "attempt-allowance": [*approve(100, 99999), *grants(a), settle(a, "attempt"), *see()],
        "attempt-fill-reused": [*grants(a), *grants(refill), settle(a), *fund(100, 100000), *approve(100, 100000),
                                settle(refill, "attempt"), *see("I1", "I3")],
        "revoked": [*grants(a), tx("revoke", "Sam", DVP, "grant(bytes32,bool)", terms(a), 0), settle(a), *see()],
        "not-writer": [*grants(a), settle(a, who="Bea"), settle(a, "attempt", who="Bea"), *see()],
        # Idempotence
        "duplicate": [*grants(a), settle(a), *see(), settle(a, tick=25), settle(a, "attempt", tick=25), *see()],
        "changed-terms": [*grants(a), *grants(cheap), settle(a), *see(), settle(cheap), settle(cheap, "attempt"), *see()],
        "fill-reused": [*grants(a), *grants(refill), settle(a), *fund(100, 100000), *approve(100, 100000), *see("I1", "I3"),
                        settle(refill), *see("I1", "I3")],
        "zero-id": [*grants(zero), *see(), settle(zero), settle(zero, "attempt"), *see()],
        # Competition for the same 100 units
        "compete-a-first": [*grants(a), *grants(b), settle(a), *see("I1", "I2"), settle(b), *see("I1", "I2")],
        "compete-b-first": [*grants(a), *grants(b), settle(b), *see("I1", "I2"), settle(a), *see("I1", "I2")],
        "compete-attempt": [*grants(a), *grants(b), settle(a), settle(b, "attempt"), *see("I1", "I2")],
        "compete-refreshed": [*approve(200, 200000), *grants(a), *grants(late), settle(a), *see("I1", "I2"),
                              settle(late), *see("I1", "I2")],
        "unreserved-spend": [*grants(a), tx("spend", "Sam", TEST, "transfer(address,uint256)", WHO["Kim"], 40),
                             *see(), settle(a), *see()],
        # The client never sees the first settle result
        "lost-ack": [*grants(a), *see(), settle(a, nonce=1), *see(), settle(a, nonce=1), *see(), settle(a, nonce=2), *see()],
        # Failures that are not business dispositions
        "attempt-overflow": [*grants(huge), *see(), settle(huge, "attempt"), *see()],
        "attempt-mute": [deploy("deploy Mute", "Kim", "MuteAsset"), deploy("deploy MuteDvP", "Kim", "Dvp", "LAB1", "P0", TEST, MUTE),
                         tx("approve", "Sam", TEST, "approve(address,uint256)", MUTE_DVP, 100), *grants(mute, MUTE_DVP),
                         *see(at=MUTE_DVP), settle(mute, "attempt", "Kim", MUTE_DVP), *see(at=MUTE_DVP)],
        "attempt-starved": [*grants(a), *see(), settle(a, "attempt", gas=120000), *see(), settle(a, "attempt"), *see()],
        "halt": [*grants(a), *see(), settle(a, gas=40000), *see()],
        "malformed": [*grants(a), *[settle(i) for i in (instruction(domain="FOREIGN"), instruction(policy=2),
                      instruction(rules=2), instruction(security=GBP), instruction(units=0), instruction(fill=0))],
                      settle(instruction(policy=2), "attempt"), *see()],
    })

# --- Decoding ---

def split(hexdata):
    raw = bytes.fromhex(hexdata[2:])
    return [raw[n:n + 32] for n in range(0, len(raw), 32)]


def ident(b):
    """Render a right-padded ASCII identifier, otherwise hex."""
    s = b.rstrip(b"\0")
    return s.decode() if s and len(s) < 20 and all(32 < c < 127 for c in s) else "0x" + b.hex()


number = lambda b: int.from_bytes(b, "big")
party = lambda b: NAMES.get("0x" + b[12:].hex(), "0x" + b[12:].hex())
rawhex = lambda b: "0x" + b.hex()
DISPOSITION = ("None", "Settled", "Rejected")
disposition = lambda b: DISPOSITION[number(b)]

EVENTS = {  # signature: indexed fields, data fields
    "Transfer(address,address,uint256)": (dict(sender=party, to=party), dict(value=number)),
    "Approval(address,address,uint256)": (dict(owner=party, spender=party), dict(value=number)),
    "Freeze(address,bool)": (dict(account=party), dict(on=number)),
    "Granted(address,bytes32,bool)": (dict(party=party, terms=rawhex), dict(on=number)),
    "Settled(bytes32,bytes32,bytes32,uint64,uint256,uint256,bytes32)":
        (dict(id=ident, fill=ident, terms=rawhex), dict(sequence=number, units=number, pence=number, head=rawhex)),
    "Rejected(bytes32,bytes32,bytes)": (dict(id=ident, terms=rawhex), None),
    "Replayed(bytes32,uint8,uint64)": (dict(id=ident), dict(disposition=disposition, sequence=number)),
}
ERRORS = {
    "NotWriter()": (), "WrongDomain()": (), "ZeroId()": (), "WrongPolicy()": (), "WrongAsset()": (), "InvalidAmount()": (),
    "IdConflict(bytes32)": (ident,), "StaleParent(bytes32,bytes32)": (ident, ident), "Expired(uint256,uint256)": (number, number),
    "NotGranted(address)": (party,), "FillAlreadySettled(bytes32,bytes32)": (ident, ident), "Frozen(address)": (party,),
    "InsufficientBalance(address,uint256,uint256)": (party, number, number),
    "InsufficientAllowance(address,uint256,uint256)": (party, number, number), "Panic(uint256)": (number,),
}


@lru_cache(None)
def topic(signature):
    return "0x" + keccak(signature.encode()).hex()


def error(output):
    """[name, *args], or ['empty'] when the callee returned no reason."""
    if output == "0x":
        return ["empty"]
    for sig, kinds in ERRORS.items():
        if output.startswith(topic(sig)[:10]):
            return [sig.split("(")[0], *(k(w) for k, w in zip(kinds, split("0x" + output[10:]), strict=True))]
    raise ValueError("unknown error " + output)


def dynamic(parts, at):
    start = number(parts[at]) // 32
    return "0x" + b"".join(parts[start + 1:])[:number(parts[start])].hex()


def event(log):
    for sig, (indexed, body) in EVENTS.items():
        if log["topics"][0] == topic(sig):
            row = dict(emitter=NAMES[log["address"]], event=sig.split("(")[0])
            row |= {k: f(word(t)) for (k, f), t in zip(indexed.items(), log["topics"][1:], strict=True)}
            parts = split(log["data"])
            if body is None:
                return row | dict(reason=error(dynamic(parts, 0)))
            return row | {k: f(w) for (k, f), w in zip(body.items(), parts, strict=True)}
    raise ValueError("unknown event")


def view(label, output):
    parts = split(output)
    if label.startswith("record."):
        parts = parts[1:]
        reason = dynamic(parts, 3)
        return [disposition(parts[1]), number(parts[2]), error(reason) if reason != "0x" else None, rawhex(parts[0])]
    return ident(parts[0]) if label == "head" else number(parts[0])


def decode(steps):
    """Transactions in order, and one state dict per run of consecutive views."""
    txs, states, viewing = [], [], False
    for s in steps:
        if "status" not in s:
            if not viewing:
                states.append({})
            states[-1][s["label"]] = view(s["label"], s["output"])
            viewing = True
            continue
        viewing = False
        t = dict(s, wei=[int(v) for v in s["wei"]], beneficiary_wei=[int(v) for v in s["beneficiary_wei"]])
        t["events"] = [event(l) for l in s.get("logs", [])]
        if s["status"] == "revert":
            t["error"] = error(s["output"])
        elif s["status"] == "success" and s["label"] in ("settle", "attempt"):
            d, n = split(s["output"])
            t["returned"] = [disposition(d), number(n)]
        t["calls"] = [dict(depth=f["depth"], to=NAMES.get(f["to"]), result=f["result"], output=f["output"],
                           events=[event(l) for l in f["logs"]]) for f in s["frames"] if f["kind"] != "Create"]
        txs.append(t)
    return dict(txs=txs, states=states)


def effects(output, logs):
    """Compact identity of return data (or created address) and logs, used to compare two engines."""
    return hashlib.sha256(json.dumps([output, logs], sort_keys=True).encode()).hexdigest()


def keccak_preimages():
    """Every input hashed to build, name or decode the scenarios: addresses, terms, heads, selectors, topics."""
    global keccak
    seen, plain = set(), keccak
    keccak = lambda data: (seen.add(bytes(data)), plain(data))[1]
    topic.cache_clear()
    try:
        assert (TEST, GBP, DVP, MUTE, MUTE_DVP) == tuple(
            created_by(WHO[who], n) for who, n in (("Registrar", 0), ("CashIssuer", 0), ("Writer", 0), ("Kim", 0), ("Kim", 1)))
        plan()
        for signature in (*EVENTS, *ERRORS):
            topic(signature)
    finally:
        keccak = plain
    return seen


def keccak_summary(function):
    """Preimage count and one digest over every (preimage, hash) pair under the given Keccak."""
    pairs = sorted((p.hex(), function(p).hex()) for p in keccak_preimages())
    return [len(pairs), hashlib.sha256(json.dumps(pairs).encode()).hexdigest()]


def raw(path=None):
    return json.loads(Path(path or os.environ.get("DVP_RESULTS", COMMITTED)).read_text())


def load(path=None):
    results = raw(path)
    return {"setup": decode(results["setup"]), **{k: decode(v) for k, v in results["scenarios"].items()}}


def run(runner):
    out = subprocess.run([runner], input=json.dumps(plan()), text=True, capture_output=True, check=True).stdout
    return json.loads(out)


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 3:
        # One observation per line keeps the committed trace compact and diffable.
        out, line = run(sys.argv[2]), lambda v: json.dumps(v, sort_keys=True, separators=(",", ":"))
        block = lambda steps: "[\n" + ",\n".join(map(line, steps)) + "]"
        print(f'{{"engine":{line(out["engine"])},"setup":{block(out["setup"])},"scenarios":{{')
        print(",\n".join(f"{line(k)}:{block(v)}" for k, v in out["scenarios"].items()) + "}}")
    elif sys.argv[1:] == ["show"]:
        for name, r in load().items():
            for t in r["txs"]:
                if name == "setup" or t["label"] in ("settle", "attempt"):
                    print(f"{name:18} {t['label']:16} {t['status']:12} gas {t.get('gas_used', 0):>8} nonce {t['nonce'][0]}->{t['nonce'][1]}",
                          t.get("returned", ""), t.get("error", t.get("reason", "")), [e["event"] for e in t["events"]])
    else:
        sys.exit(__doc__)
