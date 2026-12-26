#!/usr/bin/env python3
"""The Execution Layer Specification as a third engine: the same input and reply lines as BEVM and REVM.

It needs an EELS checkout and its libraries, see README.md. The specification decides which engine is right, so a reply
here is worked out by its own Python code. A refusal gets the test suite's name where one exception has one.
"""
import json
import sys
import threading

from ethereum.crypto.hash import Hash32
from ethereum.exceptions import InvalidSignatureError, InvalidTransaction, NonceMismatchError
from ethereum.forks.osaka import fork, state_tracker, transactions, vm
from ethereum.state import Account
from ethereum.state_mpt import State, apply_changes_to_state, set_account, set_storage, store_code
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
outputs = []
call = fork.process_message_call


def watched(message):
    """The receipt has no return data, so keep it from here."""
    outputs.append(call(message))
    return outputs[-1]


fork.process_message_call = watched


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


def refusal(tx, exc):
    if isinstance(exc, NonceMismatchError):
        return "NONCE_MISMATCH_TOO_" + ("LOW" if "low" in str(exc) else "HIGH")
    if type(exc).__name__ == "NonceOverflowError":
        return "NONCE_IS_MAX" if int(tx.nonce) == 2**64 - 1 else "NONCE_OVERFLOW"
    if type(exc).__name__ == "InsufficientTransactionGasError":
        # The specification has one error for both. The suite names the larger cause.
        low = tx.gas < transactions.calculate_intrinsic_cost(tx).regular
        return "INTRINSIC_GAS_TOO_LOW" if low else "INTRINSIC_GAS_BELOW_FLOOR_GAS_COST"
    return NAMES.get(type(exc).__name__, f"{type(exc).__name__}: {exc}")


def execute(case):
    stop = lambda status, reason: {"id": case["id"], "status": status, "reason": reason}
    if case["fork"] != "Osaka":
        return stop("unsupported", f"fork {case['fork']}")
    env, state = case["env"], load(case["pre"])
    block = state_tracker.BlockState(pre_state=state)
    data = raw(case["txbytes"])
    try:
        # A block holds a legacy transaction as a list and any other as bytes.
        tx = fork.decode_transaction(transactions.rlp.decode_to(transactions.LegacyTransaction, data) if data[:1] >= b"\xc0" else Bytes(data))
    except (RLPException, InvalidTransaction, InvalidSignatureError, ValueError, OverflowError) as exc:
        return stop("invalid", f"transaction decode: {type(exc).__name__}: {exc}")
    environment = vm.BlockEnvironment(
        chain_id=U64(1), state=block, block_gas_limit=Uint(number(env["currentGasLimit"])), block_hashes=[],
        coinbase=Bytes20(raw(env["currentCoinbase"])), number=Uint(number(env["currentNumber"])),
        base_fee_per_gas=Uint(number(env["currentBaseFee"])), time=U256(number(env["currentTimestamp"])),
        prev_randao=Bytes32(raw(env["currentRandom"])), excess_blob_gas=U64(number(env["currentExcessBlobGas"])),
        parent_beacon_block_root=Hash32(bytes(32)))
    result = vm.BlockOutput()
    outputs.clear()
    try:
        fork.process_transaction(environment, result, tx, Uint(0))
    except InvalidTransaction as exc:
        return stop("invalid", refusal(tx, exc))
    except IndexError as exc:
        return stop("unsupported", f"block hash is not in the input: {exc}")
    apply_changes_to_state(state, state_tracker.extract_block_diff(block))
    logs = [{"address": "0x" + x.address.hex(), "topics": ["0x" + t.hex() for t in x.topics], "data": "0x" + x.data.hex()} for x in result.block_logs]
    return {"id": case["id"], "status": "accepted", "output": "0x" + outputs[0].return_data.hex(), "gasUsed": int(result.block_gas_used),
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
