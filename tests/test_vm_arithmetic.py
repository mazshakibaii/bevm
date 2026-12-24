"""V05-06 arithmetic at the JSONL frame seam, 0x01 ADD to 0x0b SIGNEXTEND.

Expected values come from Python integers, never from an engine. Set BEVM_FRAME and REVM_FRAME to run the executables.
"""
import json
import os
import random
import subprocess
import unittest

ENGINES = {"bevm": os.environ.get("BEVM_FRAME"), "revm": os.environ.get("REVM_FRAME")}
M = 1 << 256
TOP = 1 << 255
MAX = M - 1
# op: (name, inputs, static gas)
OPS = {1: ("add", 2, 3), 2: ("mul", 2, 5), 3: ("sub", 2, 3), 4: ("div", 2, 5), 5: ("sdiv", 2, 5), 6: ("mod", 2, 5),
       7: ("smod", 2, 5), 8: ("addmod", 3, 8), 9: ("mulmod", 3, 8), 10: ("exp", 2, 10), 11: ("signextend", 2, 5)}
EDGES = [0, 1, 2, 3, 31, 32, 255, 256, (1 << 63), (1 << 64) - 1, 1 << 64, (1 << 64) + 1, (1 << 128) - 1, 1 << 128,
         (1 << 192) - 1, 1 << 192, TOP - 1, TOP, TOP + 1, MAX - 1, MAX]
# Limb patterns that make a 64-bit quotient estimate too large, so the divider must correct it.
HARD = [(TOP, (1 << 191) + 1), (MAX - (1 << 64), (1 << 128) - 1), ((TOP - 1) << 1, (1 << 255) + MAX % (1 << 64)),
        ((1 << 255) - 1, (1 << 191) + (1 << 64) - 1), ((1 << 191) + 3, (1 << 189) + 1),
        (0x7fffffffffffffff << 192 | 0x8000000000000000 << 128, 0x8000000000000000 << 128 | 1),
        (0x8000 << 176 | 0xfffe << 64, 0x8000 << 112 | 0xffff)]


def signed(x):
    return x - M if x >= TOP else x


def oracle(op, x, y, n=0):
    """The Yellow Paper definition on unbounded integers. `x` is the top of the stack."""
    if op == 1: return (x + y) % M
    if op == 2: return x * y % M
    if op == 3: return (x - y) % M
    if op == 4: return x // y if y else 0
    if op == 6: return x % y if y else 0
    if op == 8: return (x + y) % n if n else 0
    if op == 9: return x * y % n if n else 0
    if op == 10: return pow(x, y, M)
    if op == 11:
        if x >= 31: return y
        size = 8 * (x + 1)
        low = y % (1 << size)
        return (low - (1 << size)) % M if low >> (size - 1) else low
    # Signed division truncates toward zero, and the remainder takes the sign of the dividend.
    a, b = signed(x), signed(y)
    if b == 0: return 0
    quotient = abs(a) // abs(b)
    if op == 5: return (quotient if (a < 0) == (b < 0) else -quotient) % M
    left = abs(a) % abs(b)
    return (-left if a < 0 else left) % M


def cost(op, args):
    """PUSH32 per input, the opcode, then PUSH0 MSTORE PUSH1 PUSH0 RETURN with one memory word."""
    dynamic = 50 * ((args[1].bit_length() + 7) // 8) if op == 10 else 0
    return 3 * len(args) + OPS[op][2] + dynamic + 13


def program(op, args):
    return "0x" + "".join(f"7f{a:064x}" for a in reversed(args)) + f"{op:02x}5f5260205ff3"


def cases():
    rng = random.Random(19)

    def word():
        limbs = [rng.choice((0, 1, 1 << 63, (1 << 64) - 1, rng.getrandbits(64))) for _ in range(4)]
        return sum(v << 64 * i for i, v in enumerate(limbs)) >> rng.choice((0, 0, 1, 64, 77, 128, 192, 200))

    for op, (_, inputs, _) in OPS.items():
        if inputs == 2:
            for x in EDGES:
                for y in EDGES:
                    yield op, (x, y)
            for pair in HARD:
                yield op, pair
            for _ in range(400):
                yield op, (word(), word())
        else:
            few = [0, 1, 2, (1 << 64) - 1, 1 << 128, TOP, MAX - 1, MAX]
            for x in few:
                for y in few:
                    for n in few:
                        yield op, (x, y, n)
            for _ in range(800):
                yield op, (word(), word(), word())
    for at in range(33):
        for y in (0x7f << 8 * min(at, 31), 0x80 << 8 * min(at, 31), int("80" * 32, 16), int("7f" * 32, 16)):
            yield 11, (at, y)


class Oracle(unittest.TestCase):
    def test_literals(self):
        # Worked examples from the opcode definitions, so the oracle itself is checked.
        for op, args, want in ((1, (MAX, 1), 0), (3, (0, 1), MAX), (4, (7, 0), 0), (5, (TOP, MAX), TOP),
                               (5, (M - 7, 2), M - 3), (7, (M - 8, 3), M - 2), (7, (8, M - 3), 2),
                               (8, (MAX, 2, 2), 1), (9, (MAX, MAX, 12), 9), (10, (0, 0), 1), (10, (2, 256), 0),
                               (11, (0, 0xff), MAX), (11, (0, 0x7f), 0x7f), (11, (31, TOP), TOP)):
            self.assertEqual(oracle(op, *args), want, (op, args))


@unittest.skipUnless(all(ENGINES.values()), "native engines not supplied")
class Engines(unittest.TestCase):
    def check(self, rows):
        text = "".join(json.dumps({"id": str(i), "fork": "Osaka", "code": code, "gas": gas}) + "\n"
                       for i, (code, gas, *_) in enumerate(rows))
        for engine, path in ENGINES.items():
            done = subprocess.run([path], input=text, text=True, capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            got = [json.loads(line) for line in done.stdout.splitlines()]
            self.assertEqual(len(got), len(rows), engine)
            bad = [(rows[i], g) for i, g in enumerate(got)
                   if g != {"id": str(i), "status": rows[i][2], "gasLeft": rows[i][3], "output": rows[i][4]}]
            self.assertEqual(bad[:3], [], f"{engine}: {len(bad)} of {len(rows)} differ")

    def test_results_at_exact_gas(self):
        self.check([(program(op, a), cost(op, a), "success", 0, f"0x{oracle(op, *a):064x}") for op, a in cases()])

    def test_one_gas_short(self):
        # The program is cut after the opcode, so the opcode itself is what runs out.
        rows = []
        for op, (_, inputs, _) in OPS.items():
            for args in ((3, 0, 5), (3, 1, 5), (3, 256, 5), (3, MAX, 5)):
                args = args[:inputs]
                code, gas = program(op, args)[:-12], cost(op, args) - 13
                rows += [(code, gas, "success", 0, "0x"), (code, gas - 1, "exception", 0, "0x")]
        self.check(rows)

    def test_underflow(self):
        self.check([("0x" + "5f" * (inputs - 1) + f"{op:02x}", 10000, "exception", 0, "0x")
                    for op, (_, inputs, _) in OPS.items()])


if __name__ == "__main__":
    unittest.main()
