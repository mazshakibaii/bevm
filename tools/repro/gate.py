#!/usr/bin/env python3
"""Bind the frozen Osaka selection to its fixture bytes before the kit scores it.

Run no engine here. The kit's scorer trusts the manifest and reported statuses.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "parity/tools"))
import parity
from parity import require

PIN = json.loads((ROOT / "evidence/S02/lock.json").read_text())["selection"]


def selection(manifest):
    data = manifest.read_bytes()
    require(hashlib.sha256(data).hexdigest() == PIN["sha256"], "Manifest differs from the frozen selection")
    rows = [json.loads(line) for line in data.splitlines()]
    require(len(rows) == PIN["denominator"], "Denominator differs from the frozen selection")
    return rows


def content_hash(case):
    # EELS fixtures/base.py hashes the case without _info as compact JSON with sorted keys.
    body = {k: v for k, v in case.items() if k != "_info"}
    text = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return "0x" + hashlib.sha256(text.encode()).hexdigest()


def verify(manifest, fixtures):
    rows = selection(manifest)
    for row in rows:
        case = json.loads((fixtures / row["json_path"]).read_text())[row["id"]]
        require(content_hash(case) == row["fixture_hash"], "Fixture content differs: " + row["id"])
    print(f"{len(rows)} fixtures match the frozen index. None executed.")


def extract(manifest, archive, fixtures):
    with archive.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == parity.PIN["sha256"],
                "Release SHA-256 mismatch")
    wanted = {"fixtures/" + row["json_path"]: row["json_path"] for row in selection(manifest)}
    fixtures.mkdir(parents=True)
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if member.isfile() and member.name in wanted:
                path = fixtures / wanted.pop(member.name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(member).read())
            if not wanted:
                break
    require(not wanted, f"Archive lacks {sorted(wanted)}")
    verify(manifest, fixtures)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for name, last in (("extract", "archive"), ("verify", None), ("score", "results")):
        s = sub.add_parser(name)
        s.add_argument("manifest", type=Path)
        s.add_argument("fixtures", type=Path, help="New directory for extract")
        if last:
            s.add_argument(last, type=Path)
    args = p.parse_args()
    if args.action == "extract":
        extract(args.manifest, args.archive, args.fixtures)
        return 0
    verify(args.manifest, args.fixtures)
    return parity.score(args.manifest, args.results) if args.action == "score" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, OSError, tarfile.TarError, EOFError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
