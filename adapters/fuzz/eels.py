#!/usr/bin/env python3
"""The Execution Layer Specification as a third engine: the same input and reply lines as BEVM and REVM.

It needs an EELS checkout and its libraries, see README.md. The specification decides which engine is right, so a reply
here is worked out by its own Python code. A refusal gets the test suite's name where one exception has one.
"""
from dataclasses import fields
from functools import lru_cache
from importlib import import_module
import json
import sys
import threading

from ethereum.crypto.hash import Hash32
from ethereum.exceptions import InvalidSignatureError, InvalidTransaction, NonceMismatchError
from ethereum.state import Account
from ethereum.state_mpt import State, apply_changes_to_state, set_account, set_storage, store_code
from ethereum_rlp import rlp
from ethereum_rlp.exceptions import RLPException
from ethereum_types.bytes import Bytes, Bytes20, Bytes32
from ethereum_types.numeric import U64, U256, Uint

NAMES = {
    "InvalidSignatureError": "INVALID_SIGNATURE_VRS", "InsufficientBalanceError": "INSUFFICIENT_ACCOUNT_FUNDS",
    "GasUsedExceedsLimitError": "GAS_ALLOWANCE_EXCEEDED",
    "InvalidSenderError": "SENDER_NOT_EOA", "WrongChainIdError": "INVALID_CHAINID",
    "InsufficientMaxFeePerGasError": "INSUFFICIENT_MAX_FEE_PER_GAS", "NoBlobDataError": "TYPE_3_TX_ZERO_BLOBS",
    "InsufficientMaxFeePerBlobGasError": "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS", "BlobCountExceededError": "TYPE_3_TX_BLOB_COUNT_EXCEEDED",
    "BlobGasLimitExceededError": "TYPE_3_TX_MAX_BLOB_GAS_ALLOWANCE_EXCEEDED",
    "InvalidBlobVersionedHashError": "TYPE_3_TX_INVALID_BLOB_VERSIONED_HASH",
    "PriorityFeeGreaterThanMaxFeeError": "PRIORITY_GREATER_THAN_MAX_FEE_PER_GAS",
    "EmptyAuthorizationListError": "TYPE_4_EMPTY_AUTHORIZATION_LIST", "InitCodeTooLargeError": "INITCODE_SIZE_EXCEEDED",
    "TransactionGasLimitExceededError": "GAS_LIMIT_EXCEEDS_MAXIMUM"}
# The package of each fork that generate.py can make.
PACKAGES = {"ConstantinopleFix": "constantinople", "TangerineWhistle": "tangerine_whistle", "SpuriousDragon": "spurious_dragon"} | {
    name: name.lower() for name in ("Frontier", "Homestead", "Byzantium", "Istanbul", "Berlin", "London", "Paris", "Shanghai", "Cancun", "Prague",
                                    "Osaka", "Amsterdam")}
outputs, ends = [], []


@lru_cache(None)
def specification(name):
    """The modules of one fork. The receipt has no return data, so keep it from the function that runs the transaction."""
    fork, *rest, interpreter = (import_module(f"ethereum.forks.{PACKAGES[name]}{part}")
                                for part in (".fork", ".state_tracker", ".transactions", ".vm", ".vm.interpreter"))
    entry = "process_top_level" if hasattr(fork, "process_top_level") else "process_message_call"
    call = getattr(fork, entry)

    def watched(*args):
        outputs.append(call(*args))
        return outputs[-1]

    setattr(fork, entry, watched)
    # Before Prague that function gives no return data either, but it traces the end of the transaction.
    trace = interpreter.evm_trace

    def traced(evm, event, *args, **options):
        if type(event).__name__ == "TransactionEnd":
            # Some forks leave the output of a frame that failed. Only a revert gives any.
            ends.append(event.output if type(event.error).__name__ in ("NoneType", "Revert") else b"")
        return trace(evm, event, *args, **options)

    interpreter.evm_trace = traced
    return fork, *rest


def decode(fork, transactions, data):
    """A block holds a legacy transaction as a list and any other as bytes. Before Berlin there is no other."""
    if not hasattr(fork, "decode_transaction"):
        return rlp.decode_to(transactions.Transaction, data)
    return fork.decode_transaction(rlp.decode_to(transactions.LegacyTransaction, data) if data[:1] >= b"\xc0" else Bytes(data))


def number(text):
    return int(text, 16)


def raw(text):
    return bytes.fromhex(text[2:])


def quantity(value):
    text = f"{int(value):x}"
    return "0x" + "0" * (len(text) % 2) + text


def load(pre):
    state = State()
    for address, x in pre.items():
        at = Bytes20(raw(address))
        set_account(state, at, Account(Uint(number(x["nonce"])), U256(number(x["balance"])), store_code(state, Bytes(raw(x["code"])))))
        for slot, value in x["storage"].items():
            set_storage(state, at, Bytes32(number(slot).to_bytes(32, "big")), U256(number(value)))
    return state


def dump(state):
    return {"0x" + address.hex(): {
        "nonce": quantity(x.nonce), "balance": quantity(x.balance), "code": "0x" + state.get_code(x.code_hash).hex(),
        "storage": {"0x" + k.hex(): quantity(v) for k, v in state._storage_tries[address]._data.items()} if address in state._storage_tries else {}}
        for address, x in state._main_trie._data.items()}


def refusal(transactions, tx, exc):
    if isinstance(exc, NonceMismatchError):
        return "NONCE_MISMATCH_TOO_" + ("LOW" if "low" in str(exc) else "HIGH")
    if type(exc).__name__ == "NonceOverflowError":
        return "NONCE_IS_MAX" if int(tx.nonce) == 2**64 - 1 else "NONCE_OVERFLOW"
    if type(exc).__name__ == "InsufficientTransactionGasError":
        # The specification has one error for both. The suite names the larger cause, and gives the first name to a cost over 2^24.
        low = str(exc) != "Insufficient calldata floor"
        if str(exc) == "Insufficient gas":
            # Before Prague there is no floor, and the cost is one number.
            price = transactions.calculate_intrinsic_cost(tx)
            low = tx.gas < getattr(price, "regular", price)
        return "INTRINSIC_GAS_TOO_LOW" if low else "INTRINSIC_GAS_BELOW_FLOOR_GAS_COST"
    return NAMES.get(type(exc).__name__, f"{type(exc).__name__}: {exc}")


def execute(case):
    stop = lambda status, reason: {"id": case["id"], "status": status, "reason": reason}
    if case["fork"] not in PACKAGES:
        return stop("unsupported", f"fork {case['fork']}")
    fork, state_tracker, transactions, vm = specification(case["fork"])
    env, state = case["env"], load(case["pre"])
    block = state_tracker.BlockState(pre_state=state)
    data = raw(case["txbytes"])
    try:
        tx = decode(fork, transactions, data)
    except (RLPException, InvalidTransaction, InvalidSignatureError, ValueError, OverflowError) as exc:
        return stop("invalid", f"transaction decode: {type(exc).__name__}: {exc}")
    value = lambda name: number(env.get(name, "0x00"))
    known = {
        "chain_id": U64(1), "state": block, "block_gas_limit": Uint(value("currentGasLimit")), "block_hashes": [],
        "coinbase": Bytes20(raw(env["currentCoinbase"])), "number": Uint(value("currentNumber")), "time": U256(value("currentTimestamp")),
        "difficulty": Uint(value("currentDifficulty")), "base_fee_per_gas": Uint(value("currentBaseFee")),
        "prev_randao": Bytes32(value("currentRandom").to_bytes(32, "big")), "excess_blob_gas": U64(value("currentExcessBlobGas")),
        "parent_beacon_block_root": Hash32(bytes(32)), "slot_number": U64(value("slotNumber"))}
    if hasattr(vm, "BlockAccessListBuilder"):
        known["block_access_list_builder"] = vm.BlockAccessListBuilder()
    environment = vm.BlockEnvironment(**{f.name: known[f.name] for f in fields(vm.BlockEnvironment)})
    result = vm.BlockOutput()
    outputs.clear()
    ends.clear()
    try:
        fork.process_transaction(environment, result, tx, Uint(0))
    except InvalidTransaction as exc:
        return stop("invalid", refusal(transactions, tx, exc))
    except IndexError as exc:
        return stop("unsupported", f"block hash is not in the input: {exc}")
    apply_changes_to_state(state, state_tracker.extract_block_diff(block))
    logs = [{"address": "0x" + x.address.hex(), "topics": ["0x" + t.hex() for t in x.topics], "data": "0x" + x.data.hex()} for x in result.block_logs]
    # From Amsterdam on the block's gas is not what the sender pays.
    paid = getattr(result, "cumulative_gas_used", result.block_gas_used)
    # A creation that collides ends without a trace and without output.
    output = getattr(outputs[0], "return_data", ends[-1] if ends else b"")
    return {"id": case["id"], "status": "accepted", "output": "0x" + output.hex(), "gasUsed": int(paid),
            "success": outputs[0].error is None, "logs": logs, "post": dump(state)}


def main():
    for line in sys.stdin:
        case = json.loads(line)
        try:
            reply = execute(case)
        except Exception as exc:
            reply = {"id": case["id"], "status": "error", "reason": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    # A call takes several Python frames.
    sys.setrecursionlimit(100_000)
    threading.stack_size(512 << 20)
    thread = threading.Thread(target=main)
    thread.start()
    thread.join()
