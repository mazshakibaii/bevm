"""Independent S03 JSONL checks for both executables. No oracle sent to either."""
import json
import operator
import random
import subprocess
import sys

rng = random.Random(17)
cases = []
expected = []
def add(code, gas, outcome):
    key = f"probe-{len(cases)}"
    cases.append(json.dumps(dict(id=key, fork="Osaka", code="0x"+code, gas=gas)))
    expected.append((key, *outcome))

halt = ("exception", 0, "0x")
for op, combine in [("14",operator.eq), ("16",operator.and_), ("17",operator.or_), ("18",operator.xor)]:
    add(op, 100, halt)
    add("5f"+op, 100, halt)
    for i in range(64):
        x = rng.getrandbits(256)
        y = [x, x ^ (1 << (i * 13 % 256)), rng.getrandbits(256), 0][i%4]
        code = f"7f{x:064x}7f{y:064x}{op}5f5260205ff3"
        for gas in (21,22,300):
            add(code, gas, halt if gas<22 else ("success", gas-22, f"0x{combine(x,y):064x}"))
for exe in sys.argv[1:]:
    p = subprocess.run([exe], input="\n".join(cases)+"\n", text=True, capture_output=True, check=True, timeout=30)
    got = [(r["id"],r["status"],r["gasLeft"],r["output"]) for r in map(json.loads,p.stdout.splitlines())]
    assert len(got)==len(expected)
    wrong = [(a,b) for a,b in zip(got, expected) if a!=b]
    print(exe,len(got),"frames",len(wrong),"wrong",wrong[:1])
    assert not wrong
