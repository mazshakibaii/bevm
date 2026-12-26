#!/usr/bin/env python3
"""Turn the frozen Osaka selection into engine inputs and a separate oracle.

freeze ARCHIVE     write the manifest from CURATED, once, before any engine runs
extract ARCHIVE DIR  write DIR/inputs.jsonl and DIR/oracle.jsonl and check them against the manifest
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "parity/tools"), str(ROOT / "adapters/state")]
import parity
from parity import require
from harness import digest

MANIFEST = ROOT / "evidence/state-baseline/manifest.jsonl"
VALIDITY = "tests/prague/eip7623_increase_calldata_cost/test_transaction_validity.py::test_transaction_validity_type_"
PORTED = "tests/ported_static/"
NONCE = "tests/frontier/validation/test_transaction.py::test_tx_nonce[fork_Osaka-state_test-nonce_diff_"
WITHIN = "floor_gas_less_than_or_equal_to_intrinsic_gas]"
CURATED = [
    # Transfers and plain sends, types 0 and 2
    VALIDITY + "0[fork_Osaka-state_test-to_eoa-type_0-protected-exact_gas-" + WITHIN,
    VALIDITY + "1_type_2[fork_Osaka-state_test-type_2-no_access_list-to_eoa-exact_gas-" + WITHIN,
    PORTED + "stTransactionTest/test_high_gas_limit.py::test_high_gas_limit[fork_Osaka-state_test]",
    PORTED + "stNonZeroCallsTest/test_non_zero_value_transaction_call.py::test_non_zero_value_transaction_call[fork_Osaka-state_test]",
    # SSTORE, CLZ, a refund, child calls, a log, a creation and a failed frame
    "tests/london/eip1559_fee_market_change/test_tx_type.py::test_eip1559_tx_validity[fork_Osaka-valid-state_test]",
    "tests/osaka/eip7939_count_leading_zeros/test_eip_mainnet.py::test_clz_mainnet[fork_Osaka-state_test-clz-all-zeros]",
    PORTED + "stRefundTest/test_refund_call_a.py::test_refund_call_a[fork_Osaka-state_test]",
    PORTED + "stRevertTest/test_revert_prefound_call.py::test_revert_prefound_call[fork_Osaka-state_test]",
    PORTED + "stTransactionTest/test_internal_call_hitting_gas_limit_success.py::test_internal_call_hitting_gas_limit_success[fork_Osaka-state_test]",
    PORTED + "stArgsZeroOneBalance/test_log1_non_const.py::test_log1_non_const[fork_Osaka-state_test--v0]",
    PORTED + "stCreateTest/test_create_contract_sstore_during_init.py::test_create_contract_sstore_during_init[fork_Osaka-state_test]",
    PORTED + "stEIP1559/test_low_gas_limit.py::test_low_gas_limit[fork_Osaka-state_test--g2]",
    # Transactions that must be refused, each for a stated reason
    NONCE + "-1-expected_exception_TransactionException.NONCE_MISMATCH_TOO_LOW]",
    NONCE + "1-expected_exception_TransactionException.NONCE_MISMATCH_TOO_HIGH]",
    "tests/frontier/validation/test_transaction.py::test_tx_max_nonce[fork_Osaka-state_test]",
    "tests/frontier/validation/test_transaction.py::test_sender_balance_insufficient_state_test[fork_Osaka-state_test]",
    VALIDITY + "0[fork_Osaka-state_test-to_eoa-type_0-protected-insufficient_gas-floor_gas_greater_than_intrinsic_gas]",
    VALIDITY + "1_type_2[fork_Osaka-state_test-type_2-no_access_list-to_eoa-insufficient_gas-" + WITHIN,
    PORTED + "stEIP1559/test_low_gas_price_old_types.py::test_low_gas_price_old_types[fork_Osaka-state_test-d0]",
    PORTED + "stEIP1559/test_transaction_intinsic_bug_paris.py::test_transaction_intinsic_bug_paris[fork_Osaka-state_test]",
]


def content_hash(case):
    # EELS fixtures/base.py: compact JSON with sorted keys, without _info. Same rule as tools/repro/gate.py.
    text = json.dumps({k: v for k, v in case.items() if k != "_info"}, sort_keys=True, separators=(",", ":"))
    return "0x" + hashlib.sha256(text.encode()).hexdigest()


def inventory(archive, *forks):
    """The kit's own state_test selection for the forks, with its opaque keys. Osaka by default."""
    forks = forks or ("Osaka",)
    parity.verify_archive(archive, parity.PIN)
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if member.name == "fixtures/.meta/index.json":
                index = json.load(tar.extractfile(member))
                rows = parity.prepare(index, parity.PIN["counts"])
                return {r["id"]: r for r in rows if r["fork"] in forks and r["format"] == "state_test"}
    raise ValueError("Archive has no index")


def fixtures(archive, rows):
    """Read only the named files, streaming, and never unpack to disk."""
    wanted, found = {}, {}
    for row in rows:
        wanted.setdefault("fixtures/" + row["json_path"], []).append(row)
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if member.isfile() and member.name in wanted:
                cases = json.load(tar.extractfile(member))
                for row in wanted.pop(member.name):
                    case = cases[row["id"]]
                    require(content_hash(case) == row["fixture_hash"], "Fixture content differs: " + row["id"])
                    found[row["id"]] = case
                if not wanted:
                    return found
    raise ValueError(f"Archive lacks {sorted(wanted)}")


def split(key, case, fork="Osaka"):
    """Yield (index, input, oracle) for every post variant. Inputs name nothing and hold no answers."""
    require(set(case["post"]) == {fork}, "Fork differs")
    require(int(case["config"]["chainid"], 16) == 1, "The input contract carries no chain id, so only chain 1 fits")
    for index, post in enumerate(case["post"][fork]):
        raw = post["txbytes"]
        require(len(raw) > 2 and raw.startswith("0x"), "Signed bytes are missing")
        case_id = hashlib.sha256(f"{key}:{index}".encode()).hexdigest()[:16]
        error, receipt = post.get("expectException"), post.get("receipt")
        require((error is None) == (receipt is not None), "Need a receipt or an exception")
        if error:
            require(post["state"] == case["pre"], "A refused transaction changed state")
        if receipt:
            # Before Byzantium a receipt holds the state root and says nothing about success.
            require(("status" in receipt) != ("postState" in receipt), "A receipt needs a status or a state root")
            require(receipt.get("postState", post["hash"]) == post["hash"], "The receipt has another state root")
        logs = [{k: log[k] for k in ("address", "topics", "data")} for log in receipt["logs"]] if receipt else []
        yield index, {"id": case_id, "fork": fork, "env": case["env"], "pre": case["pre"], "txbytes": raw}, {
            "id": case_id, "stateRoot": post["hash"], "logsHash": post["logs"], "post": post["state"], "logs": logs,
            "gasUsed": int(receipt["cumulativeGasUsed"], 16) if receipt else None,
            "success": receipt.get("status") if receipt else None,
            "exception": [e.removeprefix("TransactionException.") for e in error.split("|")] if error else None}


def freeze(archive):
    index = inventory(archive)
    rows = [index[i] for i in CURATED]
    require(len(set(CURATED)) == len(CURATED), "Repeated selection")
    cases = fixtures(archive, rows)
    lines = []
    for row in rows:
        for number, given, want in split(row["key"], cases[row["id"]]):
            lines.append({**row, "variant": number, "variants": len(cases[row["id"]]["post"]["Osaka"]), "caseId": given["id"],
                          "expect": "invalid" if want["exception"] else "accepted",
                          "inputSha256": digest(given), "oracleSha256": digest(want)})
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("x") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in lines)
    print(len(lines), "cases, manifest SHA-256", hashlib.sha256(MANIFEST.read_bytes()).hexdigest())


def extract(archive, folder):
    parity.verify_archive(archive, parity.PIN)
    rows = [json.loads(line) for line in MANIFEST.read_text().splitlines()]
    first = [r for r in rows if r["variant"] == 0]
    cases = fixtures(archive, first)
    made = {(r["key"], n): (given, want) for r in first for n, given, want in split(r["key"], cases[r["id"]])}
    require(set(made) == {(r["key"], r["variant"]) for r in rows}, "Post variants differ from the manifest")
    pairs = [made[r["key"], r["variant"]] for r in rows]
    for row, (given, want) in zip(rows, pairs):
        require((digest(given), digest(want)) == (row["inputSha256"], row["oracleSha256"]), "Differs from the manifest: " + row["id"])
    folder.mkdir(parents=True)
    for name, column in (("inputs", 0), ("oracle", 1)):
        path = folder / f"{name}.jsonl"
        path.write_text("".join(json.dumps(p[column], separators=(",", ":")) + "\n" for p in pairs))
        print(hashlib.sha256(path.read_bytes()).hexdigest(), path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    for name in ("freeze", "extract"):
        s = sub.add_parser(name)
        s.add_argument("archive", type=Path)
        if name == "extract":
            s.add_argument("folder", type=Path, help="New directory")
    args = p.parse_args()
    freeze(args.archive) if args.action == "freeze" else extract(args.archive, args.folder)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, tarfile.TarError, EOFError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
