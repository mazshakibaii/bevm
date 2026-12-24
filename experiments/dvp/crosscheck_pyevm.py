"""Replay the same calls on py-evm, a second implementation that shares no code with REVM.

  uv venv -p 3.12 VENV && uv pip install --python VENV/bin/python -r experiments/dvp/requirements.txt
  VENV/bin/python -B experiments/dvp/crosscheck_pyevm.py > evidence/S06/pyevm.json

py-evm 0.12.1b1 stops at Prague while the REVM run uses Osaka. Gas is derived from the wei the sender lost.
The harness Keccak is checked against eth-hash on every preimage the scenarios use before anything is replayed.
tests/test_dvp.py compares the output with the committed traces.
"""
from importlib.metadata import version
import json

from eth.vm.spoof import SpoofTransaction
from eth_hash.auto import keccak
from eth.constants import BLANK_ROOT_HASH
from eth.db.atomic import AtomicDB
from eth.exceptions import Revert
from eth.vm.execution_context import ExecutionContext
from eth.vm.forks.prague import PragueVM
from eth.vm.forks.prague.state import PragueState
from eth_utils import ValidationError, to_canonical_address, to_checksum_address
import harness

PRICE, BASE_FEE, CHAIN = 10, 7, 1337
db = AtomicDB()


def state(root, tick):
    return PragueState(db, ExecutionContext(b"\xfe" * 20, tick, 1, 0, b"\0" * 32, 30_000_000, (), CHAIN, BASE_FEE, 0), root)


def execute(root, step):
    s, sender = state(root, step["tick"]), to_canonical_address(step["from"])
    unsigned = PragueVM.create_unsigned_transaction(
        nonce=step.get("nonce", s.get_nonce(sender)), gas_price=PRICE, gas=step.get("gas", 4_000_000), value=0,
        to=to_canonical_address(step["to"]) if step.get("to") else b"", data=bytes.fromhex(step["data"][2:]))
    before = s.get_balance(sender)
    try:
        c = s.apply_transaction(SpoofTransaction(unsigned, from_=sender))
    except ValidationError as e:
        assert "nonce" in str(e), e
        return root, ["not-executed", 0, s.get_nonce(sender), harness.effects(None, [])]
    status = "success" if c.is_success else "revert" if isinstance(c.error, Revert) else "halt"
    logs = [dict(address="0x" + a.hex(), topics=["0x" + t.to_bytes(32, "big").hex() for t in topics], data="0x" + d.hex())
            for a, topics, d in c.get_log_entries()]
    out = to_checksum_address(c.msg.storage_address).lower() if c.msg.is_create else \
        None if status == "halt" else "0x" + c.output.hex()
    row = [status, (before - s.get_balance(sender)) // PRICE, s.get_nonce(sender), harness.effects(out, logs)]
    root = s.make_state_root()
    s.persist()
    return root, row


def replay(root, name, steps, rows):
    n = 0
    for step in steps:
        if step["op"] == "tx":
            root, rows[f"{name}/{n}/{step['label']}"] = execute(root, step)
            n += 1
    return root


for preimage in harness.keccak_preimages():
    if harness.keccak(preimage) != keccak(preimage):
        raise SystemExit("harness Keccak disagrees with eth-hash on 0x" + preimage.hex())
plan, rows = harness.plan(), {}
genesis = state(BLANK_ROOT_HASH, 0)
for who, wei in plan["funded"].items():
    genesis.set_balance(to_canonical_address(who), int(wei))
start = genesis.make_state_root()
genesis.persist()
start = replay(start, "setup", plan["setup"], rows)
for name, steps in plan["scenarios"].items():
    replay(start, name, steps, rows)
head = {"engine": f"py-evm {version('py-evm')} Prague", "columns": "status, gas used, nonce after, sha256 of output and logs",
        "keccak": [f"eth-hash {version('eth-hash')} with pycryptodome {version('pycryptodome')}", *harness.keccak_summary(keccak)]}
body = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in rows.items())
print(json.dumps(head)[:-1] + ', "transactions": {\n' + body + "\n}}")
