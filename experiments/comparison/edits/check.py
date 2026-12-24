#!/usr/bin/env python3
"""Hidden evaluator for changes A (TAKE) and B (account QUERY).

Usage: check.py a|b /absolute/path/to/binary
Exit 0: all traces pass. 1: wrong behaviour. 2: usage or host error (no verdict).
"""
import os
import random
import re
import subprocess
import sys

# Expected values worked out by hand from the issue text.
HAND_A = [
    ("W07BW09R0DR0XR0", "970"), ("W07BT0DR0", "77"), ("W07", "-"), ("BC", "-"),
    ("X", "-"), ("R0R1R2R3", "0000"), ("W04XR0", "0"), ("W01BW02BW03CR0DR0", "31"),
    ("T0", "0"), ("W13T1R1", "30"), ("W12T1T1", "20"), ("W12BT1CR1", "20"),
    ("W12BBT1CDR1", "22"), ("W12BBT1DCR1", "22"), ("W12BT1R1W15DT1R1", "2020"),
    ("W01W12W23W34T2R0R1R2R3", "31204"), ("W15XT1R1", "00"),
    ("W36BBBBT3DR3CCCR3", "666"), ("W36BBBBT3CCCCR3", "60"),
    ("W36BBBBT3CCCDR3", "66"), ("W04BT0CBW08DT0", "40"), ("W04BT0DXT0", "40"),
    ("W05BT0W03CR0", "53"), ("W09BT0BW02CR0DR0", "929"), ("W04BW05T0DT0", "54"),
    ("T3W31T3", "01"), ("W26T2BR2W27DR2", "600"),
    ("T0" * 96, "0" * 96), ("W09" + "T0" * 95, "9" + "0" * 94),
]
HAND_B = [
    ("A0BA1DA1A1", "5400"), ("Q1Q1A1Q1", "7900"), ("BC", "0"), ("X", "0"),
    ("A0", "100"), ("A7A7", "2700"), ("A4XA4", "5200"), ("BBA2CDA2", "5200"),
    ("Q0", "100"), ("Q7", "2600"), ("Q7A7", "5200"), ("A3Q3", "2700"),
    ("BQ2CA2", "5200"), ("BA2CQ2", "2700"), ("BA2DQ2", "5200"),
    ("BBA2CDQ2", "5200"), ("BBA2CCQ2", "2700"), ("A4XQ4", "5200"),
    ("A4XA4Q4", "5300"), ("XQ0", "100"), ("BA1Q1DQ1", "5300"), ("A5BQ5DQ5", "2800"),
    ("BBBBA6CCCCQ6", "2700"), ("BBBBA6CCCDQ6", "5200"), ("Q0A0Q0", "300"),
    ("BA1BQ2A2DQ1Q2CQ1Q2", "13200"), ("Q1XA1Q1", "5300"),
    ("A1A2A3A4A5A6A7Q1Q2Q3Q4Q5Q6Q7", "18900"),
    ("Q1" * 96, "249600"), ("Q0" * 96, "9600"), ("A1Q1" * 48, "12100"),
]


def expected(change, trace):
    """Declarative oracle: search history instead of keeping snapshots or a journal.

    An earlier effect is visible unless a scope holding it has since rolled back.
    """
    ops = re.findall(r"W[0-3][0-9]|[RT][0-3]|[AQ][0-7]|[BCDX]", trace)
    opened, undone = [], []
    for i, op in enumerate(ops):
        if op == "B":
            opened.append(i)
        elif op in "CD":
            start = opened.pop()
            if op == "D":
                undone.append((start, i))

    def latest(now, kinds, key):
        for i in range(now - 1, -1, -1):
            if any(b < i < d < now for b, d in undone):
                continue
            if ops[i] == "X" or (ops[i][0] in kinds and ops[i][1] == key):
                return ops[i]
        return "X"

    if change == "a":
        out = ""
        for i, op in enumerate(ops):
            if op[0] in "RT":
                hit = latest(i, "WT", op[1])
                out += hit[2] if hit[0] == "W" else "0"
        return out or "-"
    return str(sum(
        100 if op[1] == "0" or latest(i, "A", op[1])[0] == "A" else 2600
        for i, op in enumerate(ops) if op[0] in "AQ"))


def generate(change, rng):
    """One valid trace: 1..96 commands, depth at most 4, balanced, X only at depth 0."""
    size = rng.choice((8, 16, 32, 64, 96))
    keys = rng.sample(range(4 if change == "a" else 8), rng.randint(1, 3))
    ops, depth = [], 0
    while len(ops) + depth < size:
        room = size - len(ops) - depth
        roll = rng.random()
        if roll < 0.18 and depth < 4 and room >= 2:
            ops.append("B")
            depth += 1
        elif roll < 0.34 and depth:
            ops.append(rng.choice("CD"))
            depth -= 1
        elif roll < 0.38 and not depth:
            ops.append("X")
        else:
            key = str(rng.choice(keys))
            kind = rng.choice("WWRTT" if change == "a" else "AQQ")
            ops.append(kind + key + (str(rng.randint(1, 9)) if kind == "W" else ""))
    ops += [rng.choice("CD") for _ in range(depth)]
    return "".join(ops)


def host_error(message):
    print(f"error: {message}", file=sys.stderr)
    sys.exit(2)


def run(binary, trace):
    """Return (stdout without its line ending, problem or None)."""
    try:
        done = subprocess.run([binary, trace], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=5)
    except subprocess.TimeoutExpired:
        return "", "timed out after 5s"
    except OSError as err:
        host_error(f"cannot execute {binary}: {err}")
    text = done.stdout.decode("ascii", "backslashreplace")
    if done.returncode:
        return text, f"exit status {done.returncode}"
    return text[:-1] if text.endswith("\n") else text, None


def main(argv):
    if len(argv) != 3 or argv[1] not in ("a", "b"):
        host_error("usage: check.py a|b /absolute/path/to/binary")
    change, binary = argv[1:]
    if not os.path.isabs(binary):
        host_error(f"binary path must be absolute: {binary}")
    if not (os.path.isfile(binary) and os.access(binary, os.X_OK)):
        host_error(f"not an executable file: {binary}")

    cases = HAND_A if change == "a" else HAND_B
    for trace, want in cases:
        if expected(change, trace) != want:
            host_error(f"oracle disagrees with hand value for {trace}")
    rng = random.Random(f"bevm-45-{change}")
    seen = dict(cases)
    while len(seen) < len(cases) + 170:
        trace = generate(change, rng)
        seen.setdefault(trace, expected(change, trace))

    failures = 0
    for trace, want in seen.items():
        got, problem = run(binary, trace)
        if problem or got != want:
            failures += 1
            if failures <= 5:
                print(f"FAIL {trace}\n  expected {want!r}, got {got!r}"
                      + (f" ({problem})" if problem else ""))
            if problem and problem.startswith("timed out"):
                print(f"change {change}: stopped at first timeout")
                return 1
    print(f"change {change}: {len(seen) - failures}/{len(seen)} traces passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
