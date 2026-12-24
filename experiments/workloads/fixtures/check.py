#!/usr/bin/env python3
"""Check engine replies without an engine: python3 check.py DIR CASE < REPLIES

Reads one bevm.tx_accepted reply per transaction, without a timing line. A small Python model decodes each input's call
data and works out the output, logs, nonces, balances, fees and every storage slot after that transaction. Gas is compared
with gas.json, which pyevm.py produced. Exits 1 at the first difference. Stdlib only.
"""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "dvp"))
from harness import keccak  # stdlib only, checked against eth-hash in #6

PRICE, BASE_FEE = 9, 7
FIELDS = {"id", "status", "output", "gasUsed", "success", "logs", "post"}


class Mismatch(Exception):
    pass


def expect(what, got, want):
    if type(got) is not type(want) or got != want:
        raise Mismatch(f"{what}: got {str(got)[:300]}, want {str(want)[:300]}")


def number(text):
    return 0 if text == "0x" else int(text, 16)


def word(value):
    return f"{value:064x}"


@lru_cache(None)
def topic(signature):
    return "0x" + keccak(signature.encode()).hex()


@lru_cache(None)
def entry(slot, *keys):
    for key in keys:
        slot = int(keccak(bytes.fromhex(word(key) + word(slot))).hex(), 16)
    return slot


def state(accounts):
    out = {}
    for a, x in accounts.items():
        expect("account fields", set(x), {"nonce", "balance", "code", "storage"})
        slots = {number(k): number(v) for k, v in x["storage"].items()}
        expect("one spelling per slot", len(slots), len(x["storage"]))
        out[number(a)] = {"nonce": number(x["nonce"]), "balance": number(x["balance"]), "code": x["code"].lower(),
                          "storage": {k: v for k, v in slots.items() if v}}
    expect("one spelling per account", len(out), len(accounts))
    return out


class Model:
    def __init__(self, first):
        self.world, self.env = state(first["pre"]), first["env"]
        self.logs, self.used = [], 0

    def log(self, address, signature, indexed, values):
        self.logs.append({"address": f"0x{address:040x}", "topics": [topic(signature)] + ["0x" + word(v) for v in indexed],
                          "data": "0x" + "".join(map(word, values))})

    def move(self, token, sender, to, value):
        slots, a, b = self.world[token]["storage"], entry(1, sender), entry(1, to)
        expect("model has the tokens", slots.get(a, 0) >= value, True)
        slots[a] -= value
        slots[b] = slots.get(b, 0) + value
        self.log(token, "Transfer(address,address,uint256)", (sender, to), (value,))

    def swap(self, pool, sender, forward, amount, minimum, to, deadline):
        slots, now = self.world[pool]["storage"], number(self.env["currentTimestamp"])
        tokens, packed, mask = (slots[0], slots[1]), slots[2], (1 << 112) - 1
        reserves = [packed & mask, packed >> 112 & mask]
        i, o = (0, 1) if forward else (1, 0)
        # The largest whole output that keeps the product once 0.3% of the input is set aside.
        fee_in = 1000 * reserves[i] + 997 * amount
        out = reserves[o] - -(-1000 * reserves[i] * reserves[o] // fee_in)
        expect("model can swap", out >= minimum and now <= deadline and slots[3] == 1, True)
        allowance = entry(2, sender, pool)
        self.world[tokens[i]]["storage"][allowance] -= amount
        self.move(tokens[i], sender, pool, amount)
        self.move(tokens[o], pool, to, out)
        reserves[i] += amount
        reserves[o] -= out
        for n in (0, 1):
            expect("reserves equal pool balances", self.world[tokens[n]]["storage"][entry(1, pool)], reserves[n])
        slots[2] = reserves[0] | reserves[1] << 112 | now << 224
        self.log(pool, "Sync(uint112,uint112)", (), reserves)
        amounts = (amount, 0, 0, out) if forward else (0, amount, out, 0)
        self.log(pool, "Swap(address,uint256,uint256,uint256,uint256,address)", (sender, to), amounts)
        return "0x" + word(out)

    def apply(self, tx, gas):
        """Output of one transaction. `gas` sets the fees."""
        self.logs = []
        sender, to, value, data = number(tx["sender"]), number(tx["to"]), number(tx["value"]), tx["data"]
        payer, limit = self.world[sender], number(tx["gasLimit"])
        expect("sender nonce", number(tx["nonce"]), payer["nonce"])
        expect("price", (number(tx["maxFeePerGas"]), number(tx["maxPriorityFeePerGas"])), (PRICE, PRICE))
        expect("limit fits the rest of the block", self.used + limit <= number(self.env["currentGasLimit"]), True)
        expect("gas is within the limit", 21_000 <= gas <= limit, True)
        expect("sender can pay up front", payer["balance"] >= limit * PRICE + value, True)
        self.used += gas
        payer["nonce"] += 1
        payer["balance"] -= gas * PRICE + value
        for account, wei in ((to, value), (number(self.env["currentCoinbase"]), gas * (PRICE - BASE_FEE))):
            self.world.setdefault(account, {"nonce": 0, "balance": 0, "code": "0x", "storage": {}})["balance"] += wei
        if data == "0x":
            expect("plain transfer has no code to run", self.world[to]["code"], "0x")
            return "0x"
        selector, args = data[:10], [int(data[n:n + 64], 16) for n in range(10, len(data), 64)]
        if selector == topic("transfer(address,uint256)")[:10]:
            self.move(to, sender, *args)
            return "0x" + word(1)
        expect("selector", selector, topic("swapExactIn(bool,uint256,uint256,address,uint256)")[:10])
        return self.swap(to, sender, *args)


def check(lines, replies, gas):
    """Total gas, or Mismatch."""
    expect("number of replies", len(replies), len(lines))
    expect("number of gas values", len(gas), len(lines))
    model = Model(lines[0])
    supplies = {a: x["storage"][0] for a, x in model.world.items() if x["storage"] and 1 not in x["storage"]}
    for n, (line, reply, used) in enumerate(zip(lines, replies, gas)):
        at = line["id"]
        expect(f"{at} later prestate is empty", n == 0 or line["pre"] == {}, True)
        expect(f"{at} environment", line["env"], model.env)
        expect(f"{at} fields", set(reply), FIELDS)
        for name, want in (("id", at), ("status", "accepted"), ("success", True), ("gasUsed", used)):
            expect(f"{at} {name}", reply[name], want)
        expect(f"{at} output", reply["output"].lower(), model.apply(line["tx"], used))
        logs = [{"address": x["address"].lower(), "topics": [t.lower() for t in x["topics"]], "data": x["data"].lower()}
                for x in reply["logs"]]
        expect(f"{at} logs", logs, model.logs)
        post = state(reply["post"])
        expect(f"{at} post accounts", sorted(map(hex, post)), sorted(map(hex, model.world)))
        for a, want in model.world.items():
            for field in want:
                expect(f"{at} post {a:#042x} {field}", post[a][field], want[field])
    # Every slot of a token but its supply is a balance or an allowance, so sum the known holders.
    for token, supply in supplies.items():
        slots = model.world[token]["storage"]
        expect("token supply", sum(slots.get(entry(1, a), 0) for a in model.world), supply)
    return model.used


def main(directory, case):
    lines = [json.loads(x) for x in (Path(directory) / f"{case}.jsonl").read_text().splitlines()]
    replies = [json.loads(x) for x in sys.stdin]
    used = check(lines, replies, json.loads((HERE / "gas.json").read_text())[case])
    print(f"{case}: {len(lines)} transactions, {used} gas, all checks pass")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: check.py DIR CASE < REPLIES")
    try:
        main(*sys.argv[1:])
    except (Mismatch, KeyError, ValueError, TypeError, AttributeError) as e:
        sys.exit(f"{sys.argv[2]}: {type(e).__name__}: {e}")
