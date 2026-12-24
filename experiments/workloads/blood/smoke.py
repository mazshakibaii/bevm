"""Functional checks of the Blood workload adapter on a tiny block. Usage: smoke.py BIN. No timing claim.

The expected values are worked out by hand from the fee rules and the opcode prices.
"""
import copy
import json
import subprocess
import sys

SENDER, FRIEND, COUNTER, MINER = ("0x" + pair * 20 for pair in ("33", "44", "55", "99"))
ENV = {"currentCoinbase": MINER, "currentGasLimit": "0x07270e00", "currentNumber": "0x01", "currentTimestamp": "0x03e8",
       "currentRandom": "0x" + "00" * 32, "currentDifficulty": "0x00", "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"}
# Slot 0 += 1, then log the new value under topic 42 and return it.
# 21000 + SLOAD 2100 + SSTORE 2900 + LOG1 1006 + MSTORE 6 + 28 for the pushes, ADD and DUP1.
CODE, CALL = "0x60015f5401805f555f52602a60205fa160205ff3", 27040
START = 10**9


def account(balance, code="0x", storage=None):
    return {"nonce": "0x00", "balance": hex(balance), "code": code, "storage": storage or {}}


def line(name, nonce, to, value="0x", pre=None):
    return {"id": name, "fork": "Osaka", "env": ENV, "pre": pre or {},
            "tx": {"type": 0, "sender": SENDER, "nonce": f"0x{nonce:02x}" if nonce else "0x", "gasLimit": "0x0186a0",
                   "to": to, "value": value, "data": "0x", "maxFeePerGas": "0x09", "maxPriorityFeePerGas": "0x09",
                   "accessList": []}}


BLOCK = [line("pay", 0, FRIEND, "0x05", {SENDER: account(START), COUNTER: account(0, CODE, {"0x00": "0x05"})}),
         line("count-6", 1, COUNTER), line("count-7", 2, COUNTER)]


def run(rows, *args):
    text = "".join(json.dumps(r) + "\n" for r in rows)
    return subprocess.run([sys.argv[1], *args], input=text, text=True, capture_output=True, timeout=60)


def number(x):
    return int(x, 16)


def post(reply):
    return {a: (number(x["nonce"]), number(x["balance"]), x["code"],
                {number(k): number(v) for k, v in x["storage"].items()}) for a, x in reply["post"].items()}


done = run(BLOCK, "3")
assert done.returncode == 0 and not done.stderr, done
*replies, total = map(json.loads, done.stdout.splitlines())
assert [r.pop("id") for r in replies] == ["pay", "count-6", "count-7"]
spent = 0
for i, (reply, gas, count) in enumerate(zip(replies, (21000, CALL, CALL), (5, 6, 7), strict=True)):
    word = f"0x{count:064x}"
    logs = [{"address": COUNTER, "topics": [f"0x{42:064x}"], "data": word}] if i else []
    spent += gas
    assert post(reply) == {SENDER: (i + 1, START - 5 - 9 * spent, "0x", {}), FRIEND: (0, 5, "0x", {}),
                           COUNTER: (0, 0, CODE, {0: count}), MINER: (0, 2 * spent, "0x", {})}, reply
    del reply["post"]
    assert reply == {"status": "accepted", "gasUsed": gas, "success": True, "output": word if i else "0x", "logs": logs}
assert type(total["elapsedNs"]) is int and total.pop("elapsedNs") > 0
assert total == {"iterations": 3, "gasUsed": spent}


def refused(want, change, *args):
    rows = copy.deepcopy(BLOCK)
    change(rows)
    done = run(rows, *(args or ("1",)))
    assert done.returncode != 0 and not done.stdout and want in done.stderr, (want, done)


def edit(i, part, **values):
    return lambda rows: rows[i][part].update(values)


for args in ((), ("0",), ("-1",), ("x",), ("1", "1")):
    done = run(BLOCK, *args)
    assert done.returncode == 2 and not done.stdout, done
refused("no transactions", list.clear)
refused("repeated id", lambda rows: rows[2].update(id="pay"))
refused("own prestate", lambda rows: rows[1].update(pre={FRIEND: account(1)}))
refused("another environment", lambda rows: rows[1].update(env=ENV | {"currentNumber": "0x02"}))
refused("not a type 0 call", edit(1, "tx", type=2))
refused("not a type 0 call", edit(1, "tx", to="0x"))
refused("invalid transaction: NONCE_MISMATCH_TOO_HIGH", edit(2, "tx", nonce="0x03"))
refused("invalid transaction", edit(0, "tx", value="0x" + "ff" * 8))
refused("did not succeed", edit(1, "tx", gasLimit="0x6000"))
refused("unsupported", edit(1, "tx", to="0x" + "00" * 19 + "01"))


def room(gas):
    return [r | {"env": ENV | {"currentGasLimit": hex(gas)}} for r in BLOCK]


# The last transaction needs its whole limit of 100000 after the gas already used.
NEED = 21000 + CALL + 100000
assert run(room(NEED), "1").returncode == 0
refused("count-7 does not fit", lambda rows: rows.__setitem__(slice(None), room(NEED - 1)))
refused("malformed", lambda rows: rows[1].update(expected=1))
print("smoke: ok")
