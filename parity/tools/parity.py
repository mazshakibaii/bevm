#!/usr/bin/env python3
"""BEVM test catalogue, frame check and evidence counter. Standard library only."""
import argparse
import collections
import hashlib
import json
from pathlib import Path

import subprocess
import sys
import tarfile

DATA = Path(__file__).resolve().parents[1] / "data"
PIN = json.loads((DATA / "release.json").read_text())
STATUSES = ("pass", "fail", "unsupported", "skip", "crash", "timeout", "error")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_archive(path, pin):
    require(path.stat().st_size == pin["bytes"], "Archive size differs from release")
    with path.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == pin["sha256"],
                "Release SHA-256 mismatch")
    # Read only the fixture index. Do not extract or run anything from the archive.
    with tarfile.open(path, "r|gz") as archive:
        for member in archive:
            if member.isfile() and member.name.split("/")[-2:] == [".meta", "index.json"]:
                stream = archive.extractfile(member)
                return json.load(stream)
    raise ValueError("Missing .meta/index.json")


def prepare(index, counts):
    rows = index["test_cases"]
    require(index["test_count"] == len(rows), "Index length mismatch")
    actual = collections.Counter(c["format"] for c in rows)
    require(actual == counts, f"Unexpected fixture totals {actual}")
    unique = set()
    for row in rows:
        for name in ("id", "format", "json_path", "fixture_hash"):
            require(isinstance(row.get(name), str) and row[name], f"Missing {name}")
        require(isinstance(row.get("fork"), str) and row["fork"], "Unclassified fork")
        key = [row[k] for k in ("format", "fork", "json_path", "id", "fixture_hash")]
        identity = json.dumps(key, separators=(",", ":"), ensure_ascii=False)
        row["key"] = hashlib.sha256(identity.encode()).hexdigest()
        require(row["key"] not in unique, "Duplicate fixture identity")
        unique.add(row["key"])
    return rows


def select(args):
    rows = prepare(verify_archive(args.archive, PIN), PIN["counts"])
    chosen = [r for r in rows if (not args.fork or r["fork"] in args.fork)
              and (not args.format or r["format"] in args.format)
              and (not args.match or args.match.lower() in (r["id"]+" "+r["json_path"]).lower())]
    require(chosen, "Empty selection. Check fork, format and optional substring.")
    groups = collections.Counter((r["fork"], r["format"]) for r in chosen)
    forks = args.fork or []
    formats = args.format or []
    require(all(any(g[0] == f for g in groups) for f in forks), "An explicit fork is empty")
    require(all(any(g[1] == f for g in groups) for f in formats), "An explicit format is empty")
    require(all((f,s) in groups for f in forks for s in formats), "An explicit pair is empty")
    for (fork, form), count in sorted(groups.items()):
        print(f"{fork:40} {form:35} {count:7,}")
    print(f"{len(chosen):,} fixtures selected from {len(rows):,}")
    if args.out:
        with args.out.open("x", encoding="utf8") as out:
            for row in chosen:
                out.write(json.dumps(row, separators=(",", ":"))+"\n")
        print("Keep the selection and its SHA-256 with the run evidence.")
        with args.out.open("rb") as f:
            print("Manifest SHA-256", hashlib.file_digest(f, "sha256").hexdigest())


def readlines(path):
    with path.open(encoding="utf8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                require(isinstance(row, dict), "Expected JSON object per line")
                yield row


def score(manifest, results):
    group_for = {}
    totals = collections.Counter()
    for row in readlines(manifest):
        k = row["key"]
        require(isinstance(k, str) and k and k not in group_for, "Bad or duplicate case key")
        group = (row["fork"], row["format"])
        group_for[k] = group
        totals[group] += 1
    require(group_for, "Empty manifest")
    seen = set()
    reports = collections.defaultdict(collections.Counter)
    for result in readlines(results):
        k, status = result["key"], result["status"]
        require(k in group_for and k not in seen, "Unknown or duplicate result: "+str(k))
        require(status in STATUSES, "Unknown status: "+str(status))
        seen.add(k)
        reports[group_for[k]][status] += 1
    ok = True
    for group in sorted(totals):
        counter = reports[group]
        counter["missing"] = totals[group] - sum(counter.values())
        print(*group, str(counter["pass"])+"/"+str(totals[group]), dict(counter))
        ok &= counter["pass"] == totals[group]
    print("All selected cases passed." if ok else "Incomplete or failed selection.")
    return 0 if ok else 1


def smoke(command, timeout):
    rows = list(readlines(DATA / "smoke.jsonl"))
    require(command, "Supply a frame adapter command after --")
    # No expected outputs go to the adapter.
    inp = "".join(json.dumps({k:v for k,v in t.items() if k != "expected"})+"\n" for t in rows)
    res = subprocess.run(command, input=inp, text=True, stdout=subprocess.PIPE, timeout=timeout)
    require(res.returncode == 0, f"Adapter exited with {res.returncode}")
    expected = {r["id"]:r["expected"] for r in rows}
    require(len(rows) == len(expected) > 0, "Bad smoke inventory")
    seen = set()
    failures = 0
    for line in res.stdout.splitlines():
        obj = json.loads(line)
        name = obj["id"]
        require(name in expected and name not in seen, "Unknown or duplicate id: "+str(name))
        seen.add(name)
        want = expected[name]
        for k, v in want.items():
            if type(obj.get(k)) != type(v) or obj[k] != v:
                failures += 1
                print("FAIL", name, k, "expected", v, "got", obj.get(k))
                break
    print(f"Smoke: {len(seen)-failures}/{len(rows)} passed. Missing {len(rows)-len(seen)}.")
    return int(failures > 0 or len(seen) != len(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("inventory", help="Verify the pinned archive and optionally write JSONL")
    s.add_argument("archive", type=Path)
    s.add_argument("--fork", action="append", help="Exact index label, repeatable")
    s.add_argument("--format", action="append", choices=PIN["counts"])
    s.add_argument("--match", help="Substring in test ID or path for development only")
    s.add_argument("--out", type=Path, help="New manifest filename")
    t = sub.add_parser("score", help="Audit a single run against an immutable selection")
    t.add_argument("manifest", type=Path)
    t.add_argument("results", type=Path)
    u = sub.add_parser("smoke", help="Run isolated frames over JSON lines")
    u.add_argument("--timeout", type=int, default=60)
    u.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.action == "inventory":
        select(args)
        return 0
    if args.action == "score":
        return score(args.manifest, args.results)
    return smoke(args.command[1:] if args.command[:1] == ["--"] else args.command, args.timeout)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, OSError, tarfile.TarError,
            subprocess.SubprocessError, EOFError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
