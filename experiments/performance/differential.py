"""The engine before and after, on random frames. Usage: differential.py BUILD_DIR FRAMES SEED...

Compares the whole output of both `frame` binaries: results through the fast path, and every step with --trace. The random
frames are those of tests/test_vm_random.py plus shapes aimed at the fast path. Also checks frames against workloads.run.
"""
import importlib.util
import json
from pathlib import Path
import random
import resource
import subprocess
import sys

import workloads

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("vm_random", HERE.parents[1] / "tests/test_vm_random.py")
vm_random = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vm_random)
OPS = [*workloads.TWO, 8, 9, 0x15, 0x19, 0x50, 0x51, 0x52, 0x53, 0x59, 0x5a, *range(0x80, 0xa0)]


def shaped(rng):
    """Deep or empty stacks, high limbs, real loops and code that ends inside PUSH data."""
    pick = rng.randrange(4)
    if pick == 0:
        return bytes(rng.choice((0x58, 0x5a, 0x5f)) for _ in range(rng.choice((31, 32, 33, 64, 1022, 1023, 1024)))) + \
            bytes(rng.choice(OPS + [0x5f] * 20) for _ in range(rng.randrange(1, 12)))
    out = b"".join(vm_random.operand(rng) for _ in range(rng.choice((0, 1, 2, 3, 20))))
    body = b"".join(vm_random.operand(rng) if rng.random() < 0.5 else bytes([rng.choice(OPS)]) for _ in range(rng.randrange(30)))
    if pick == 1:
        head = out + workloads.push(rng.randrange(1, 9), 1)
        return head + b"\x5b" + body + bytes.fromhex("6001900380") + workloads.push(len(head), 2) + b"\x57"
    if pick == 2:
        return (out + body + rng.choice((b"\x60", b"\x61\x05", b"\x7f\x01", b"\x68\1\2\3\4")))
    return out + body + workloads.RETURN_TOP


def ask(exe, text, *flags):
    done = subprocess.run([exe, *flags], input=text, text=True, capture_output=True, timeout=300)
    assert done.returncode == 0, done.stderr[-500:]
    return done.stdout


def main():
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))  # also for both engines
    build, count, seeds = Path(sys.argv[1]), int(sys.argv[2]), list(map(int, sys.argv[3:]))
    bad = 0
    for seed in seeds:
        rng = random.Random(seed)
        rows = []
        for i in range(count):
            code = vm_random.code(rng) if i % 2 else shaped(rng)
            rows.append({"id": str(i), "fork": rng.choice(("Prague", "Osaka")), "code": "0x" + code.hex(),
                         "gas": rng.choice((rng.randrange(100), rng.randrange(400), 5_000, 100_000, 2**64 - 1 if i % 50 == 1 and len(code) < 40
                                            and not {0x56, 0x57} & set(code) else 20_000))})
        text = "".join(json.dumps(r) + "\n" for r in rows)
        old, new = (ask(build / f"{s}-frame", text) for s in ("old", "new"))
        same = old == new
        small = "".join(json.dumps(r) + "\n" for r in rows[:count // 5])
        steps = [ask(build / f"{s}-frame", small, "--trace") for s in ("old", "new")]
        checked = wrong = 0
        kinds = {}
        for row, line in zip(rows, new.splitlines()):
            got = json.loads(line)
            kinds[got["status"]] = kinds.get(got["status"], 0) + 1
            code = bytes.fromhex(row["code"][2:])
            if row["gas"] < 2**63 and got["status"] != "unsupported":
                try:
                    want = workloads.run(code, row["gas"])
                except (NotImplementedError, OverflowError, MemoryError):
                    continue
                checked += 1
                if want != (got["status"], got["gasLeft"], bytes.fromhex(got["output"][2:])):
                    wrong += 1
                    if wrong < 3:
                        print("oracle", row, got, want)
        if not same:
            print(next((r, a, b) for r, a, b in zip(rows, old.splitlines(), new.splitlines()) if a != b))
        ok = same and steps[0] == steps[1] and not wrong
        bad |= not ok
        print(f"seed {seed}: {count} frames {'agree' if same else 'DIVERGE'}, {steps[0].count(chr(10))} trace lines "
              f"{'agree' if steps[0] == steps[1] else 'DIVERGE'}, {checked} also checked by the oracle with {wrong} wrong, {kinds}")
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
