"""Usage: check.py FRAME_BINARY. Synthetic EQ/AND/OR/XOR cases. Expected words are literals, not engine output."""
import json, subprocess, sys

X = "f0" * 8 + "0123456789abcdef" + "ff" * 8 + "8000000000000001"  # top
Y = "ff00" * 4 + "ffffffff00000000" + "00" * 8 + "8000000000000003"
Z, ONE = "0" * 64, "0" * 63 + "1"
WANT = {
    "16": "f000" * 4 + "0123456700000000" + "00" * 8 + "8000000000000001",
    "17": "fff0" * 4 + "ffffffff89abcdef" + "ff" * 8 + "8000000000000003",
    "18": "0ff0" * 4 + "fedcba9889abcdef" + "ff" * 8 + "0000000000000002",
}
rows, want = [], {}


def case(name, code, gas, status, left, out):
    for fork in ("Prague", "Osaka"):
        id = f"{name}/{fork}"
        rows.append({"id": id, "fork": fork, "code": "0x" + code, "gas": gas})
        want[id] = (status, left, "0x" + out)


def binary(name, op, x, y, out):
    # PUSH32 y, PUSH32 x, op, then MSTORE at 0 and RETURN 32 bytes. 6 + 3 + (2+3+3) + (3+2) = 22 gas.
    code = "7f" + y + "7f" + x + op + "5f5260205ff3"
    case(name, code, 22, "success", 0, out)
    case(name + "-spare", code, 1022, "success", 1000, out)
    case(name + "-short", code, 21, "exception", 0, "")


for op, out in WANT.items():
    binary(op, op, X, Y, out)
    binary(op + "-swap", op, Y, X, out)
binary("eq-same", "14", X, X, ONE)
binary("eq-zero", "14", Z, Z, ONE)
for limb in range(4):  # differ in the top bit of one limb only
    binary(f"eq-limb{limb}", "14", Z, Z[: limb * 16] + "8" + Z[limb * 16 + 1 :], Z)
for op in ("14", "16", "17", "18"):
    case(op + "-under0", op, 1000, "exception", 0, "")
    case(op + "-under1", "5f" + op, 1000, "exception", 0, "")
    case(op + "-exact", "5f5f" + op, 7, "success", 0, "")
    case(op + "-oog", "5f5f" + op, 6, "exception", 0, "")

p = subprocess.run([sys.argv[1]], input="".join(json.dumps(r) + "\n" for r in rows), capture_output=True, text=True)
if p.returncode:
    sys.exit(f"infrastructure: exit {p.returncode} {p.stderr}")
got = {r["id"]: r for r in map(json.loads, p.stdout.splitlines())}
assert got.keys() == want.keys(), "result ids differ"
bad = [i for i, w in want.items() if (got[i]["status"], got[i].get("gasLeft"), got[i].get("output")) != w]
for i in bad[:4]:
    print("FAIL", i, got[i], "want", want[i])
print(f"{len(want) - len(bad)}/{len(want)} pass")
sys.exit(bool(bad))
