#!/usr/bin/env python3
"""Freeze every state_test fixture of one fork, without choosing any, in the #21 sample's format.

  python3 -B adapters/state/corpus_freeze.py freeze ~/sprint/fixtures.tar.gz ~/sprint/corpus29
  python3 -B adapters/state/corpus_freeze.py check ~/sprint/corpus29 \\
      --roots "$HOME/sprint/stateenv/bin/python -B adapters/state/roots.py"

--fork Amsterdam freezes that fork instead of Osaka. --older freezes every fork before Osaka in one read of the
archive, each into a folder of its own, such as frontier or constantinoplefix.

freeze checks the pinned archive size and SHA-256, the release totals, the number of fixtures for the fork, every
fixture_hash and, for Osaka, the #21 sample digests. It writes a new directory for each fork, sorted by json_path, id and variant:
  inputs.jsonl    what an engine may see, one line per post variant
  oracle.jsonl    EELS answers
  manifest.jsonl  the columns of evidence/state-baseline/manifest.jsonl
  summary.json    pins, totals, file SHA-256 and the unsupported fixtures
A test that runs before a fork change counts for the earlier fork, as the release index has it.
A changed, missing or unlisted fixture stops the freeze and leaves no directory. Inputs carry no chain id, so
fixtures for another chain are listed as unsupported. They stay in the totals and must stay in any denominator.
check rereads a directory against its own digests and, with --roots, recomputes each state root and logs hash.
Neither command runs or scores an engine. Exit 0 when sound, 2 otherwise.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "adapters/state"))
import extract
import harness
from extract import parity, require

OLDER = {"Frontier": 813, "Homestead": 883, "TangerineWhistle": 881, "SpuriousDragon": 961, "Byzantium": 2332,
         "ConstantinopleFix": 2525, "Istanbul": 2652, "Berlin": 3593, "London": 3874, "Paris": 3889, "Shanghai": 4088,
         "Cancun": 11578, "Prague": 13919}
FIXTURES = {**OLDER, "Osaka": 14664, "Amsterdam": 16907}
FILES = ("inputs.jsonl", "oracle.jsonl", "manifest.jsonl")


def compact(row):
    return json.dumps(row, separators=(",", ":")) + "\n"


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def convert(row, case, fork):
    """Return the output lines for one verified fixture, or its unsupported record."""
    require(extract.content_hash(case) == row["fixture_hash"], "Fixture content differs: " + row["id"])
    posts = case["post"][fork]
    require(posts, "No post variants: " + row["id"])
    chain = int(case["config"]["chainid"], 16)
    if chain != 1:
        return [], {**row, "variants": len(posts), "reason": f"chain id {chain}"}
    out = []
    for number, given, want in extract.split(row["key"], case, fork):
        entry = {**row, "variant": number, "variants": len(posts), "caseId": given["id"],
                 "expect": "invalid" if want["exception"] else "accepted",
                 "inputSha256": harness.digest(given), "oracleSha256": harness.digest(want)}
        out.append((entry, compact(given), compact(want)))
    return out, None


def collect(archive, index, forks):
    """Stream the archive once and yield each fork when its last file is read, so that only unfinished ones take memory.
    Every indexed fixture must appear, and nothing else in the same folders."""
    wanted, left, found = {}, Counter(r["fork"] for r in index.values()), {f: ([], []) for f in forks}
    for row in index.values():
        wanted.setdefault("fixtures/" + row["json_path"], {})[row["id"]] = row
    # A test that runs before a fork change has its own folder, such as for_cancuntopragueattime15k.
    folders = {f"fixtures/state_tests/for_{f.lower()}/" for f in forks} | {"/".join(n.split("/")[:3]) + "/" for n in wanted}
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if not member.isfile() or not (member.name in wanted or member.name.startswith(tuple(folders))):
                continue
            rows = wanted.pop(member.name, None)
            require(rows is not None, f"File repeated or not in the index: {member.name}")
            cases = json.load(tar.extractfile(member))
            require(set(rows) <= set(cases), f"Archive lacks fixtures in {member.name}")
            require(set(cases) <= set(rows), f"Fixtures not in the index: {member.name}")
            for name, row in rows.items():
                fork = row["fork"]
                made, unsupported = found[fork]
                lines, refused = convert(row, cases[name], fork)
                made += lines
                unsupported += [refused] if refused else []
                left[fork] -= 1
                if not left[fork]:
                    made.sort(key=lambda m: (m[0]["json_path"], m[0]["id"], m[0]["variant"]))
                    unsupported.sort(key=lambda r: (r["json_path"], r["id"]))
                    yield fork, made, unsupported
                    del found[fork], made, unsupported
    require(not wanted, f"Archive lacks {sorted(wanted)[:5]}")


def write(folder, made, unsupported, sample=None):
    """Write one fork's files into a new or empty folder and return its summary."""
    rows = {m[0]["caseId"]: m[0] for m in made}
    require(len(rows) == len(made), "Case ids collide")
    if sample:
        for i, row in harness.parse_manifest(sample).items():
            require(rows.get(i) == row, "Differs from the #21 sample: " + row["id"])
    extra = sum(r["variants"] for r in unsupported)
    invalid = sum(r["expect"] == "invalid" for r in rows.values())
    every = [*rows.values(), *unsupported]
    folder.mkdir(exist_ok=True)
    for name, column in zip(FILES, ([m[1] for m in made], [m[2] for m in made], [compact(m[0]) for m in made])):
        with (folder / name).open("w", encoding="utf8") as f:
            f.writelines(column)
    summary = {
        "archive": {k: parity.PIN[k] for k in ("bytes", "sha256")},
        "releaseCounts": parity.PIN["counts"],
        "totals": {"fixtures": len({r["key"] for r in every}), "files": len({r["json_path"] for r in every}),
                   "variants": len(made) + extra, "accepted": len(made) - invalid, "invalid": invalid,
                   "unsupportedFixtures": len(unsupported), "unsupportedVariants": extra},
        "sha256": {name: file_hash(folder / name) for name in FILES},
        "unsupported": unsupported}
    (folder / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def freeze(archive, folder, places, expected=FIXTURES, sample=extract.MANIFEST):
    """Freeze each fork in places, into that path under the new folder. Return the summaries by fork."""
    if folder.exists():
        raise FileExistsError(f"{folder} exists")
    index = extract.inventory(archive, *places)
    counts = Counter(r["fork"] for r in index.values())
    for fork in places:
        require(counts[fork] == expected[fork], f"{counts[fork]} {fork} fixtures, expected {expected[fork]}")
    partial = folder.with_name(folder.name + ".partial")
    partial.mkdir(parents=True)
    try:
        summaries = {fork: write(partial / places[fork], made, unsupported, sample if fork == "Osaka" else None)
                     for fork, made, unsupported in collect(archive, index, places)}
        require(set(summaries) == set(places), "Lost a fork")
        partial.rename(folder)
    except BaseException:
        shutil.rmtree(partial)
        raise
    return summaries


def check(folder, roots=None, timeout=600, workers=4):
    """Return the number of sound cases."""
    summary = json.loads((folder / "summary.json").read_text())
    for name in FILES:
        harness.require(file_hash(folder / name) == summary["sha256"][name], f"{name} SHA-256 differs from the summary")
    rows, _, oracle = harness.load(folder, folder / "manifest.jsonl")
    if roots:
        sent = [{"id": i, "post": harness.allocation(o["post"]), "logs": harness.log_list(o["logs"])} for i, o in oracle.items()]
        with ThreadPoolExecutor(workers) as pool:
            parts = pool.map(lambda n: harness.hashes(roots, sent[n::workers], timeout), range(workers))
            found = {i: pair for part in parts for i, pair in part.items()}
        bad = [rows[i]["id"] for i, pair in found.items() if pair != (oracle[i]["stateRoot"], oracle[i]["logsHash"])]
        for name in bad:
            print("roots differ", name, file=sys.stderr)
        harness.require(not bad, f"{len(bad)} roots differ from EELS")
    return len(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("freeze")
    s.add_argument("archive", type=Path)
    s.add_argument("folder", type=Path, help="New directory")
    one = s.add_mutually_exclusive_group()
    one.add_argument("--fork", choices=FIXTURES, default="Osaka")
    one.add_argument("--older", action="store_true", help="Every fork before Osaka, each in its own folder in FOLDER")
    s = sub.add_parser("check")
    s.add_argument("folder", type=Path)
    s.add_argument("--roots", help="Root command with the roots.py line format")
    s.add_argument("--timeout", type=float, default=600)
    s.add_argument("--workers", type=int, default=4, help="Root processes to run at once")
    args = p.parse_args()
    if args.action == "freeze":
        made = freeze(args.archive, args.folder, {f: f.lower() for f in OLDER} if args.older else {args.fork: "."})
        shown = {f: {k: s[k] for k in ("archive", "totals", "sha256", "unsupported")} for f, s in made.items()}
        print(json.dumps(shown if args.older else shown[args.fork], indent=1))
    else:
        print(check(args.folder, args.roots, args.timeout, args.workers), "cases sound", "with recomputed roots" if args.roots else "")


if __name__ == "__main__":
    try:
        main()
    except (harness.Stop, ValueError, TypeError, KeyError, OSError, tarfile.TarError, EOFError) as exc:
        print("ERROR", exc, file=sys.stderr)
        sys.exit(2)
