#!/usr/bin/env python3
"""Judge one program: check.py a|b /absolute/binary [--seed N], or check.py a|b --list.

Exit 0 when every case passes, 1 when the program is wrong, 2 when it could not be judged.
"""
import argparse, hashlib, os, random, re, subprocess, sys

GENERATED = 200
TIMEOUT = 5
MAX_FAILURES = 5
COMMAND = re.compile(r"W[0-3][0-9]|R[0-3]|A[0-7]|[BCDX]")

# Expected values worked out by hand from the task text.
FIXED = {
    "a": [
        ("W07BW09R0DR0XR0", "970"), ("R0", "0"), ("W00", "-"), ("BC", "-"), ("X", "-"),
        ("W01W12W23W34R0R1R2R3", "1234"), ("W01BW02CR0", "2"), ("W01BW02DR0", "1"),
        ("W01BW02BW03CDR0", "1"), ("W01BW02BW03DCR0", "2"), ("BW01BW02DR0CR0", "11"),
        ("BBBBW05CCCCR0", "5"), ("BBBBW05CCCDR0", "0"), ("BW01DBR0C", "0"),
        ("W05BW00DR0", "5"), ("W05BW00CR0", "0"), ("BW01CXR0", "0"), ("W31XR3W32R3", "02"),
        ("BW01DW02BR0DR0", "22"), ("W09" * 95 + "R0", "9"), ("R0" * 96, "0" * 96),
    ],
    "b": [
        ("A0BA1DA1A1", "5400"), ("BC", "0"), ("X", "0"), ("A0", "100"), ("A7", "2600"),
        ("A7A7", "2700"), ("BA1CA1", "2700"), ("BA1DA1", "5200"), ("BBA1CDA1", "5200"),
        ("BBA1DCA1", "5200"), ("BBBBA1CCCCA1", "2700"), ("A1XA1", "5200"), ("A0XA0", "200"),
        ("A1BA1DA1", "2800"), ("BA0DA0", "200"), ("A1A2A3A4A5A6A7", "18200"),
        ("BA1BA2DA1A2CA1A2", "8100"), ("A1" * 96, "12100"), ("A1X" * 48, "124800"),
    ],
}


def expected(task, text):
    """Decide each read or access from the history, without keeping any current state."""
    ops = COMMAND.findall(text)
    assert "".join(ops) == text and 1 <= len(ops) <= 96, text
    opened, undone = [], []  # undone: (start, end) of every scope closed by D
    for i, op in enumerate(ops):
        if op == "B":
            opened.append(i)
            assert len(opened) <= 4, text
        elif op in "CD":
            start = opened.pop()
            if op == "D":
                undone.append((start, i))
        assert op != "X" or not opened, text
    assert not opened, text

    def latest(kind, key, now):
        for i in range(now - 1, -1, -1):
            if ops[i] == "X":
                return None
            if ops[i][:2] == kind + key and not any(s < i < e < now for s, e in undone):
                return ops[i]
        return None

    if task == "a":
        reads = ((latest("W", op[1], i) or "W00")[2] for i, op in enumerate(ops) if op[0] == "R")
        return "".join(reads) or "-"
    return str(sum(100 if op == "A0" or latest("A", op[1], i) else 2600
                   for i, op in enumerate(ops) if op[0] == "A"))


def random_text(task, rng, size):
    ops, depth = [], 0
    keys = rng.sample(range(4 if task == "a" else 8), rng.randint(2, 4))
    while len(ops) < size:
        left = size - len(ops)
        if left <= depth:
            kind = rng.choice("CD")
        else:
            kinds = ("WWWRRR" if task == "a" else "AAAAAA") + ("CD" if depth else "")
            if depth < 4 and left >= depth + 2:
                kinds += "BB"
            if not depth and rng.random() < 0.3:
                kinds += "X"
            kind = rng.choice(kinds)
        depth += (kind == "B") - (kind in "CD")
        if kind in "WRA":
            kind += str(rng.choice(keys))
        ops.append(kind + str(rng.randint(0, 9)) if kind[0] == "W" else kind)
    return "".join(ops)


def generated(task, seed):
    """Cases whose answer changes when scopes and resets are ignored. Every fifth has 96 commands."""
    rng, cases = random.Random(f"{task}:{seed}"), {}
    while len(cases) < GENERATED:
        text = random_text(task, rng, 96 if len(cases) % 5 == 0 else rng.randint(8, 95))
        answer = expected(task, text)
        if answer != expected(task, re.sub("[BCDX]", "", text) or "X"):
            cases[text] = answer
    return list(cases.items())


def run(binary, text):
    try:
        done = subprocess.run([binary, text], stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    return done.returncode, done.stdout.decode("ascii", "backslashreplace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices="ab")
    parser.add_argument("binary", nargs="?")
    parser.add_argument("--seed", default="45")
    parser.add_argument("--list", action="store_true", help="print the inputs and answers")
    args = parser.parse_args()

    fixed = FIXED[args.task]
    for text, answer in fixed:
        if expected(args.task, text) != answer:
            sys.exit(f"judge is broken: {text}")
    cases = fixed + generated(args.task, args.seed)
    listing = "".join(f"{text}\t{answer}\n" for text, answer in cases)
    if args.list:
        print(listing, end="")
        return 0

    path = args.binary or ""
    if not os.path.isabs(path) or not os.path.isfile(path) or not os.access(path, os.X_OK):
        print(f"ERROR not an absolute path to an executable: {path!r}", file=sys.stderr)
        return 2
    failures = 0
    for count, (text, answer) in enumerate(cases, 1):
        try:
            code, out = run(path, text)
        except OSError as error:
            print(f"ERROR cannot run {path}: {error}", file=sys.stderr)
            return 2
        # The final newline is optional because the task does not mention it.
        if code != 0 or out not in (answer, answer + "\n"):
            failures += 1
            print(f"FAIL {args.task} {text} expected {answer!r} got {out[:200]!r} exit {code}")
            if failures == MAX_FAILURES or out == "timeout":
                print(f"FAIL {args.task}: stopped after {count} of {len(cases)} cases")
                return 1
    if failures:
        print(f"FAIL {args.task}: {failures} of {len(cases)} cases")
        return 1
    digest = hashlib.sha256(listing.encode()).hexdigest()[:16]
    print(f"PASS {args.task}: {len(cases)} cases ({len(fixed)} fixed, {len(cases) - len(fixed)} generated), "
          f"seed {args.seed}, corpus {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
