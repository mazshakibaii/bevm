"""Run both frame executables and report the first divergent step of each case, then any untraced result that differs.

Usage: compare.py BEVM REVM FRAMES [--out PAIRED.jsonl] [--quiet]
An `expected` field in FRAMES is dropped before either engine starts.
Exit 0 when every frame agrees, 1 for any divergence, 2 when a run fails, 3 when the only differences are unsupported
opcodes. A frame is compared up to the opcode that an engine does not support.

Each engine also runs without --trace and must repeat the result of its own trace, unsupported frames included. BEVM uses
its fast path only there, so equal traces alone say nothing about it.
"""
import argparse
from collections import Counter
from itertools import zip_longest
import json
from pathlib import Path
import subprocess
import sys

ENGINES = ("bevm", "revm")


def load(path):
    return {row["id"]: row for row in map(json.loads, Path(path).read_text(encoding="utf8").splitlines())}


def unsupported(rows):
    return rows[-1].get("status") == "unsupported"


def divergence(bevm, revm):
    """First unequal row, or None. Engines name halts differently, so `halt` is shown and not compared.

    Nothing after an unsupported opcode can be compared. Every row before it still is.
    """
    plain = lambda row: row and {k: v for k, v in row.items() if k != "halt"}
    end = min([len(rows) - 1 for rows in (bevm, revm) if unsupported(rows)], default=None)
    for step, (a, b) in enumerate(zip_longest(bevm[:end], revm[:end])):
        if plain(a) != plain(b):
            return {"step": step, "bevm": a, "revm": b}
    return None


def run(command, text, *flags):
    done = subprocess.run([command, *flags], input=text, text=True, stdout=subprocess.PIPE, timeout=60)
    if done.returncode:
        error(f"{' '.join([command, *flags])} exited with {done.returncode}")
    return [json.loads(line) for line in done.stdout.splitlines()]


def untraced(engine, traced, result):
    """How the result without --trace differs from the last traced row of the same engine, or None.

    The traces are compared with each other first, so this also compares the two engines' untraced results.
    """
    want = {k: v for k, v in traced[-1].items() if k != "halt"}
    return None if result == want else {"step": "untraced", "engine": engine, "traced": want, "result": result}


def results(command, text, ids):
    rows = run(command, text)
    if sorted(str(row.get("id")) for row in rows) != sorted(ids) or not all("status" in row for row in rows):
        error(f"{command} without --trace did not give one result for each frame")
    return {row.pop("id"): row for row in rows}


def trace(command, text, ids):
    rows = {name: [] for name in ids}
    for row in run(command, text, "--trace"):
        rows[row.pop("id")].append(row)
    if not all(r and "status" in r[-1] for r in rows.values()):
        error(f"{command} left a frame without a result")
    return rows


def error(message):
    print("ERROR", message, file=sys.stderr)
    sys.exit(2)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("bevm")
    p.add_argument("revm")
    p.add_argument("frames", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--quiet", action="store_true", help="Totals only")
    args = p.parse_args()
    frames = [json.loads(line) for line in args.frames.read_text(encoding="utf8").splitlines()]
    for frame in frames:
        frame.pop("expected", None)
    ids = [frame["id"] for frame in frames]
    if not ids or len(ids) != len(set(ids)):
        error("empty input or duplicate id")
    text = "".join(json.dumps(frame) + "\n" for frame in frames)
    runs = {name: trace(getattr(args, name), text, ids) for name in ENGINES}
    finals = {name: results(getattr(args, name), text, ids) for name in ENGINES}
    totals = Counter()
    paired = []
    for name in ids:
        bevm, revm = (runs[engine][name] for engine in ENGINES)
        first = divergence(bevm, revm) or next(filter(None, (untraced(e, runs[e][name], finals[e][name]) for e in ENGINES)), None)
        missing = [e for e, rows in zip(ENGINES, (bevm, revm)) if unsupported(rows)]
        verdict = "diverges" if first else "unsupported by " + " and ".join(missing) if missing else "agrees"
        totals[verdict] += 1
        paired.append({"id": name, "bevm": bevm, "revm": revm})
        if not args.quiet:
            print(f"{name}: {verdict}")
            for engine, rows in zip(ENGINES, (bevm, revm)):
                print(f"  {engine}: {len(rows) - 1} steps, {json.dumps(rows[-1])}")
        if first:
            print(f"  {name} first divergence {json.dumps(first)}")
    if args.out:
        args.out.write_text("".join(json.dumps(row) + "\n" for row in paired), encoding="utf8")
    print(f"{len(ids)} frames. " + ", ".join(f"{n} {verdict}" for verdict, n in sorted(totals.items())))
    return 1 if totals["diverges"] else 0 if totals["agrees"] == len(ids) else 3


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # Python's own exit status for a crash is 1, which here means a divergence.
        error(f"{type(exc).__name__}: {exc}")
