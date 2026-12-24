#!/usr/bin/env python3
"""Compare core/eth_trie with the published hashes of EEST Osaka state tests.

    python3 tests/trie_fixtures.py --binary ETH_TRIE (--archive fixtures.tar.gz --sha256 HEX | --extracted DIR)

DIR is the directory that holds state_tests/for_osaka. This checks commitments over post allocations and receipt logs
that the fixtures already contain. No transaction runs, so a pass says nothing about execution. Exits 1 on any mismatch
or a count other than --expect-cases / --expect-files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

PREFIX = "state_tests/for_osaka/"


def from_archive(path):
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            name = member.name.removeprefix("./").removeprefix("fixtures/")
            if member.isfile() and name.startswith(PREFIX) and name.endswith(".json"):
                yield name, archive.extractfile(member).read()


def from_directory(path):
    for file in sorted((path / PREFIX).rglob("*.json")):
        yield file.relative_to(path).as_posix(), file.read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--archive", type=Path)
    source.add_argument("--extracted", type=Path)
    parser.add_argument("--sha256", help="required with --archive")
    parser.add_argument("--expect-files", type=int, default=2192)
    parser.add_argument("--expect-cases", type=int, default=14664)
    args = parser.parse_args()
    if bool(args.archive) != bool(args.sha256):
        parser.error("--archive and --sha256 go together")
    if args.archive:
        with args.archive.open("rb") as file:
            found = hashlib.file_digest(file, "sha256").hexdigest()
        if found != args.sha256:
            sys.exit(f"archive sha256 is {found}")

    counts = dict.fromkeys(["files", "tests", "cases", "no_post_state", "no_receipt_logs", "slots", "logs",
                            "cases_with_logs"], 0)
    lines, want, digests = [], [], []
    for name, raw in from_archive(args.archive) if args.archive else from_directory(args.extracted):
        counts["files"] += 1
        digests.append(f"{hashlib.sha256(raw).hexdigest()}  {name}\n")
        for test, body in json.loads(raw).items():
            counts["tests"] += 1
            for fork, posts in body["post"].items():
                for index, post in enumerate(posts):
                    counts["cases"] += 1
                    if "state" not in post:
                        counts["no_post_state"] += 1
                        continue
                    logs = (post.get("receipt") or {}).get("logs")
                    # Without receipt logs only the state root is compared.
                    counts["no_receipt_logs"] += logs is None
                    counts["slots"] += sum(len(a["storage"]) for a in post["state"].values())
                    counts["logs"] += len(logs or [])
                    counts["cases_with_logs"] += bool(logs)
                    key = f"{name}|{test}|{fork}|{index}"
                    want.append((key, post["hash"], None if logs is None else post["logs"]))
                    # The published hashes stay on this side.
                    lines.append(json.dumps({"id": key, "post": post["state"], "logs": [
                        {field: log[field] for field in ("address", "topics", "data")} for log in logs or []]}))

    done = subprocess.run([args.binary.resolve()], input=("\n".join(lines) + "\n").encode(), stdout=subprocess.PIPE,
                          timeout=120)
    rows = [json.loads(line) for line in done.stdout.splitlines()]
    roots = hashes = 0
    failures = []
    for (key, root, logs_hash), row in zip(want, rows):
        same_root = row.get("id") == key and row.get("stateRoot") == root
        same_logs = row.get("id") == key and row.get("logsHash") == logs_hash
        roots += same_root
        hashes += logs_hash is not None and same_logs
        if not same_root or (logs_hash is not None and not same_logs):
            failures.append(key)
    ok = (not failures and done.returncode == 0 and len(rows) == len(want) and counts["no_post_state"] == 0
          and counts["files"] == args.expect_files and counts["cases"] == args.expect_cases)
    print(json.dumps({
        "ok": ok, "scope": "commitment over precomputed post state and receipt logs", "transactions_executed": 0,
        **counts, "engine_exit": done.returncode, "rows": len(rows), "state_roots_matched": roots,
        "logs_hashes_compared": sum(w[2] is not None for w in want), "logs_hashes_matched": hashes,
        "mismatched": len(failures), "first_mismatches": failures[:3],
        "input_manifest_sha256": hashlib.sha256("".join(sorted(digests)).encode()).hexdigest(),
    }, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
