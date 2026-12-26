#!/usr/bin/env python3
"""Name the cause of every event that only one program shows: explain.py BEVM REVM, two outputs of `steps` for the same cases.
Exit 1 if an event has no known cause, or if an instruction differs in a case that both programs run."""
from collections import Counter
import sys


def cases(path):
    events = []
    for line in open(path):
        words = line.split()
        if words[0] in ("step", "start", "end", "log", "selfdestruct"):
            events.append(words)
        else:
            yield words[0], events
            events = []


def causes(ours, theirs):
    i = j = 0
    while i < len(ours) or j < len(theirs):
        a, b = (x[k] if k < len(x) else ["nothing"] for x, k in ((ours, i), (theirs, j)))
        if a[0] == b[0] and (a == b or a[0] != "step"):
            i, j = i + 1, j + 1
        elif b[0] == "log" and theirs[j - 1][0] == "start" and a[0] == "end" and a[2] == "false":
            j += 1
            yield "REVM shows the transfer to a precompile that then fails"
        elif b[0] == "log" and theirs[j - 1][0] == "step" and theirs[j - 1][3] == "255" and a[0] == "end" and a[2] == "false":
            j += 1
            yield "REVM shows the transfer of a SELFDESTRUCT that cannot pay"
        elif a[0] == "selfdestruct" and a[2] in ("itself", "nothing"):
            i += 1
            yield f"REVM does not show a SELFDESTRUCT {a[1]} {a[2]}"
        elif a[0] == "start" and ours[i + 1][0] == "end" and ours[i + 1][5] in ("Ending.NoBalance", "Ending.TooDeep", "Ending.NonceLimit"):
            i += 2
            yield f"REVM does not show a creation refused for {ours[i - 1][5]}"
        elif not ours:
            yield "BEVM refuses the transaction and REVM runs it"
            return
        else:
            yield f"UNKNOWN: {a} {b}"
            return


found = Counter()
for (name, ours), (other, theirs) in zip(cases(sys.argv[1]), cases(sys.argv[2]), strict=True):
    assert name == other
    seen = set(causes(ours, theirs))
    print(name, *sorted(seen), sep="; ")
    found.update(seen or {"UNKNOWN: no difference"})
for cause, n in sorted(found.items()):
    print(n, "cases:", cause)
sys.exit(any(c.startswith("UNKNOWN") for c in found))
