#!/usr/bin/env python3
"""Third engine for #51: VENV/bin/python -B pyevm.py DIR CASE > REPLIES
Regenerate the gas file:  VENV/bin/python -B pyevm.py DIR --gas > gas.json

Runs a case on py-evm in the bevm.tx_accepted reply shape. --gas runs all four and prints only their gas. It shares no code with BEVM or REVM. Install
experiments/dvp/requirements.txt. py-evm 0.12.1b1 stops at Prague. No Osaka rule change applies to these cases: they
have no precompile call, CLZ, blob or transaction near the EIP-7825 gas cap.
"""
import json
from pathlib import Path
import sys

from eth.constants import BLANK_ROOT_HASH
from eth.db.atomic import AtomicDB
from eth.vm.execution_context import ExecutionContext
from eth.vm.forks.prague import PragueVM
from eth.vm.forks.prague.state import PragueState
from eth.vm.spoof import SpoofTransaction


def data(text):
    return bytes.fromhex(text[2:])


def number(text):
    return int(text, 16) if text != "0x" else 0


class State(PragueState):
    """Remembers every account and slot written, so a reply cannot omit one."""

    def __init__(self, *args):
        super().__init__(*args)
        self.accounts, self.slots = {}, {}

    def set_storage(self, address, slot, value):
        self.slots.setdefault(address, {})[slot] = None
        super().set_storage(address, slot, value)

    def set_balance(self, address, balance):
        self.accounts[address] = None
        super().set_balance(address, balance)


def replay(lines):
    env = lines[0]["env"]
    context = ExecutionContext(data(env["currentCoinbase"]), number(env["currentTimestamp"]), number(env["currentNumber"]), 0,
                               data(env["currentRandom"]), number(env["currentGasLimit"]), (), 1, number(env["currentBaseFee"]), 0)
    state = State(AtomicDB(), context, BLANK_ROOT_HASH)
    for account, x in lines[0]["pre"].items():
        a = data(account)
        state.set_balance(a, number(x["balance"]))
        state.set_nonce(a, number(x["nonce"]))
        state.set_code(a, data(x["code"]))
        for slot, value in x["storage"].items():
            state.set_storage(a, number(slot), number(value))
    state.persist()
    for line in lines:
        tx = line["tx"]
        sender, price = data(tx["sender"]), number(tx["maxFeePerGas"])
        before = state.get_balance(sender)
        unsigned = PragueVM.create_unsigned_transaction(
            nonce=number(tx["nonce"]), gas_price=price, gas=number(tx["gasLimit"]), to=data(tx["to"]),
            value=number(tx["value"]), data=data(tx["data"]))
        # VM.apply_transaction does this first. It clears the EIP-2929 warm set, which persist() keeps.
        state.lock_changes()
        done = state.apply_transaction(SpoofTransaction(unsigned, from_=sender))
        state.persist()
        # No sender receives ether in its own transaction, so the wei it lost gives the gas.
        spent = before - state.get_balance(sender) - (number(tx["value"]) if done.is_success else 0)
        assert spent % price == 0
        post = {}
        for a in state.accounts:
            values = {slot: state.get_storage(a, slot) for slot in state.slots.get(a, ())}
            post["0x" + a.hex()] = {"nonce": hex(state.get_nonce(a)), "balance": hex(state.get_balance(a)),
                                    "code": "0x" + state.get_code(a).hex(),
                                    "storage": {f"0x{k:064x}": hex(v) for k, v in values.items() if v}}
        yield {"id": line["id"], "status": "accepted", "output": "0x" + done.output.hex(), "gasUsed": spent // price,
               "success": done.is_success, "logs": [
                   {"address": "0x" + a.hex(), "topics": [f"0x{t:064x}" for t in topics], "data": "0x" + d.hex()}
                   for a, topics, d in done.get_log_entries()], "post": post}


def load(directory, case):
    return [json.loads(line) for line in (Path(directory) / f"{case}.jsonl").read_text().splitlines()]


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: pyevm.py DIR CASE|--gas")
    if sys.argv[2] == "--gas":
        gas = {c: [r["gasUsed"] for r in replay(load(sys.argv[1], c))] for c in ("eth", "transfer", "swap", "block")}
        print("{\n" + ",\n".join(f'  "{c}": {json.dumps(v)}' for c, v in gas.items()) + "\n}")
    else:
        for reply in replay(load(*sys.argv[1:])):
            print(json.dumps(reply, separators=(",", ":")))
