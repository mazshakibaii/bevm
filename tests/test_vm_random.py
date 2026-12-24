"""Random frames through both engines, compared after every step. REVM is the oracle here and nothing else is.

The literals live in the other test_vm files. Set BEVM_FRAME and REVM_FRAME to run this.
To run other seeds and print the totals: python3 -B tests/test_vm_random.py FRAMES SEED...
"""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINES = [os.environ.get("BEVM_FRAME"), os.environ.get("REVM_FRAME")]
# Every opcode that needs no host. PUSH, the terminators and unassigned bytes come from elsewhere in `code`.
OPS = [*range(0x01, 0x0c), *range(0x10, 0x1f), 0x20, *range(0x35, 0x3a), 0x3d, 0x3e, *range(0x50, 0x54),
       *range(0x56, 0x5c), 0x5e, *range(0x80, 0xa0)]
FRAMES = 4000


def push(value):
    size = max(1, (value.bit_length() + 7) // 8)
    return bytes([0x5f + size]) + value.to_bytes(size, "big")


def operand(rng):
    """Mostly small, so that offsets and sizes are often affordable."""
    return push(rng.choice((rng.randrange(8), rng.randrange(8), rng.randrange(300), rng.randrange(300),
                            1 << rng.randrange(256), 2**256 - 1 - rng.randrange(40), rng.getrandbits(256))))


def code(rng):
    if rng.random() < 0.1:
        return rng.randbytes(rng.randrange(1, 80))
    # A deep stack first, or most frames would end at once in an underflow.
    out = b"".join(operand(rng) for _ in range(rng.randrange(24)))
    for _ in range(rng.randrange(1, 40)):
        pick = rng.random()
        if pick < 0.35:
            out += operand(rng)
        elif pick < 0.4:
            out += b"\x5b"
        elif pick < 0.45:
            # A jump or a branch over one byte, onto a JUMPDEST unless the target is off by one.
            at = len(out) + 5 + rng.choice((0, 0, 0, 1))
            out += b"\x61" + at.to_bytes(2, "big") + bytes([rng.choice((0x56, 0x57))]) + b"\xfe\x5b"
        else:
            out += bytes([rng.choice(OPS)])
    return out + rng.choice((b"", b"\x5f\x52\x60\x20\x5f\xf3", b"\x60\x40\x5f\xfd", b"\x7f\x01"))


def compare(seed, frames):
    """Exit status and output of compare.py. Raw random bytes can reach a host opcode, so 3 is also a clean exit."""
    rng = random.Random(seed)
    rows = [{"id": str(i), "fork": rng.choice(("Prague", "Osaka")), "code": "0x" + code(rng).hex(),
             "gas": rng.choice((rng.randrange(200), 5_000, 100_000))} for i in range(frames)]
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "frames.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return subprocess.run([sys.executable, "-B", ROOT / "adapters/compare.py", *ENGINES, path, "--quiet"],
                              text=True, capture_output=True)


def problem(done):
    """Both engines must agree at every step, and stop at an unsupported opcode only together."""
    totals = (done.stdout.splitlines() or [""])[-1]
    alone = "unsupported" in totals.replace("unsupported by bevm and revm", "")
    return done.returncode not in (0, 3) or "diverges" in totals or alone


@unittest.skipUnless(all(ENGINES), "native engines not supplied")
class Random(unittest.TestCase):
    def test_every_step_agrees(self):
        done = compare(20261224, FRAMES)
        self.assertFalse(problem(done), done.stdout[-2000:] + done.stderr)


def main():
    if len(sys.argv) < 3 or not all(ENGINES):
        sys.exit("Usage: BEVM_FRAME=... REVM_FRAME=... test_vm_random.py FRAMES SEED...")
    bad = 0
    for seed in map(int, sys.argv[2:]):
        done = compare(seed, int(sys.argv[1]))
        bad |= problem(done)
        print(f"seed {seed}: {done.stdout[-2000:].strip()} {done.stderr.strip()}".strip())
    return int(bad)


if __name__ == "__main__":
    sys.exit(main())
