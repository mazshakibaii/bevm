#!/usr/bin/env python3
"""Write the synthetic #51 workloads: python3 generate.py DIR -> DIR/{eth,transfer,swap,block}.jsonl

Every line is an input of bevm.tx_parse. The first holds the whole prestate and the rest `pre: {}`. Stdlib only and
deterministic. The contracts are the pinned solc output in artifacts.json. See README.md.
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "dvp"))
from harness import keccak  # stdlib only, checked against eth-hash in #6

E18 = 10**18
SLOTS = {"supply": 0, "balance": 1, "allowance": 2, "token0": 0, "token1": 1, "reserves": 2, "unlocked": 3}
USERS, BLOCK_TXS, SWAP_DEADLINE = 32, 256, 2000
MINER = "0x" + "2a" * 20
ENV = {"currentCoinbase": MINER, "currentGasLimit": hex(30_000_000), "currentNumber": "0x01", "currentTimestamp": "0x03e8",
       "currentRandom": "0x" + "00" * 32, "currentDifficulty": "0x00", "currentBaseFee": "0x07", "currentExcessBlobGas": "0x00"}
GAS_LIMIT = {"eth": 21_000, "transfer": 100_000, "swap": 200_000}


def address(label):
    return "0x" + keccak(b"bevm workload " + label.encode())[12:].hex()


TOKENS, POOL = (address("token0"), address("token1")), address("pool")
USER = [address(f"user {n}") for n in range(USERS)]


def word(value):
    return (int(value, 16) if isinstance(value, str) else int(value)).to_bytes(32, "big")


def mapped(slot, *keys):
    """Storage slot of a Solidity mapping entry."""
    for key in keys:
        slot = int.from_bytes(keccak(word(key) + word(slot)), "big")
    return slot


def quantity(value):
    return f"0x{value:x}"


def integer(value):
    """Transaction integers are whole bytes, and zero is `0x`."""
    return "0x" + value.to_bytes((value.bit_length() + 7) // 8, "big").hex()


def prestate(users):
    contracts = json.loads((HERE / "artifacts.json").read_text())["contracts"]
    reserves = (1_000_000 * E18, 2_000_000 * E18)
    held, allowed = 10_000 * E18, 1_000_000 * E18

    def contract(name, slots):
        return {"nonce": "0x1", "balance": "0x0", "code": "0x" + contracts[name]["bin-runtime"],
                "storage": {"0x" + word(k).hex(): quantity(v) for k, v in slots.items()}}

    pre = {user: {"nonce": "0x0", "balance": quantity(E18), "code": "0x", "storage": {}} for user in users}
    for token, reserve in zip(TOKENS, reserves):
        slots = {SLOTS["supply"]: reserve + held * len(users), mapped(SLOTS["balance"], POOL): reserve}
        for user in users:
            slots[mapped(SLOTS["balance"], user)] = held
            slots[mapped(SLOTS["allowance"], user, POOL)] = allowed
        pre[token] = contract("Token", slots)
    pre[POOL] = contract("Pool", {SLOTS["token0"]: int(TOKENS[0], 16), SLOTS["token1"]: int(TOKENS[1], 16),
                                  SLOTS["reserves"]: reserves[0] | reserves[1] << 112 | 900 << 224, SLOTS["unlocked"]: 1})
    return pre


def call(signature, *args):
    return "0x" + (keccak(signature.encode())[:4] + b"".join(map(word, args))).hex()


def action(kind, n, to):
    """Target, value and call data of the n-th operation."""
    if kind == "eth":
        return to, 1_000_000_000 + n, "0x"
    if kind == "transfer":
        return TOKENS[n // 2 % 2], 0, call("transfer(address,uint256)", to, 3 * E18 + n)
    # Alternate the direction. The minimum is far below any quote here and still exercises the comparison.
    forward = n // 4 % 2 == 0
    amount = 10 * E18 + n
    return POOL, 0, call("swapExactIn(bool,uint256,uint256,address,uint256)", forward, amount, amount // 4, to, SWAP_DEADLINE)


def rows(name, plan, users):
    nonces = dict.fromkeys(users, 0)
    pre = prestate(users)
    for n, (kind, sender, to) in enumerate(plan):
        target, value, data = action(kind, n, to)
        yield {"id": f"{name}-{n:03d}-{kind}", "fork": "Osaka", "env": ENV, "pre": pre,
               "tx": {"type": 0, "sender": sender, "nonce": integer(nonces[sender]), "gasLimit": integer(GAS_LIMIT[kind]),
                      "to": target, "value": integer(value), "data": data, "maxFeePerGas": "0x09",
                      "maxPriorityFeePerGas": "0x09", "accessList": []}}
        nonces[sender] += 1
        pre = {}


def cases():
    pair = USER[:2]
    for kind in GAS_LIMIT:
        yield kind, rows(kind, [(kind, pair[0], pair[0] if kind == "swap" else pair[1])], pair)
    order = ("transfer", "eth", "transfer", "swap")
    plan = []
    for n in range(BLOCK_TXS):
        kind, sender = order[n % 4], (n + n // 4) % USERS
        plan.append((kind, USER[sender], USER[sender if kind == "swap" else (sender + 1 + n % (USERS - 1)) % USERS]))
    yield "block", rows("block", plan, USER)


def main(directory):
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    for name, lines in cases():
        text = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in lines)
        (out / f"{name}.jsonl").write_text(text)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: generate.py DIR")
    main(sys.argv[1])
