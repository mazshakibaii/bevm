"""V03, V07 and V09 at the JSONL seam: stack, bit logic and control flow.

Literals come from the handover, EIP-145 and the Yellow Paper gas tiers. Random operands use Python integers as the
oracle. Set BEVM_FRAME and REVM_FRAME to run both engines on the same rows.
"""
import json
import os
from pathlib import Path
import random
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINES = {"bevm": os.environ.get("BEVM_FRAME"), "revm": os.environ.get("REVM_FRAME")}
MAX = 2**256 - 1
MIN = 2**255
GAS = 100_000
LT, GT, SLT, SGT, EQ, ISZERO, AND, OR, XOR = range(0x10, 0x19)
BYTE, SHL, SHR, SAR = range(0x1a, 0x1e)
FAIL = ("exception", 0, "0x")


def push(value):
    return "7f" + f"{value:064x}"


def word(value):
    return "0x" + f"{value:064x}"


RET = "5f5260205ff3"  # PUSH0 MSTORE PUSH1 32 PUSH0 RETURN: 2 + 6 + 3 + 2 = 13 gas
RET_GAS = 13


def binary(op, x, y):
    """x is on top, so it is pushed last."""
    return push(y) + push(x) + f"{op:02x}" + RET


def signed(x):
    return x - 2**256 if x >> 255 else x


def expected(op, x, y):
    return {
        LT: lambda: int(x < y), GT: lambda: int(x > y),
        SLT: lambda: int(signed(x) < signed(y)), SGT: lambda: int(signed(x) > signed(y)),
        EQ: lambda: int(x == y), AND: lambda: x & y, OR: lambda: x | y, XOR: lambda: x ^ y,
        BYTE: lambda: y.to_bytes(32, "big")[x] if x < 32 else 0,
        SHL: lambda: (y << x) & MAX if x < 256 else 0,
        SHR: lambda: y >> x if x < 256 else 0,
        SAR: lambda: (signed(y) >> min(x, 256)) & MAX,
    }[op]()


@unittest.skipUnless(all(ENGINES.values()), "native engines not supplied")
class Flow(unittest.TestCase):
    def check(self, cases):
        """cases: id -> (code, gas, (status, gas left, output))"""
        text = "".join(json.dumps({"id": k, "fork": "Osaka", "code": "0x" + c, "gas": g}) + "\n"
                       for k, (c, g, _) in cases.items())
        for engine, path in ENGINES.items():
            done = subprocess.run([path], input=text, text=True, capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            rows = [json.loads(line) for line in done.stdout.splitlines()]
            self.assertEqual([r["id"] for r in rows], list(cases), engine)
            for r in rows:
                got = (r["status"], r.get("gasLeft"), r.get("output"))
                with self.subTest(engine=engine, case=r["id"]):
                    self.assertEqual(got, cases[r["id"]][2])

    def test_dup_and_swap_heights(self):
        cases = {}
        for n in range(1, 17):
            pushes = "".join(f"60{i:02x}" for i in range(1, n + 1))  # bottom is 1, top is n
            dup, swap = f"{0x7f + n:02x}", f"{0x8f + n:02x}"
            left = GAS - 3 * n - 3 - RET_GAS
            cases[f"dup{n}"] = (pushes + dup + RET, GAS, ("success", left, word(1)))
            cases[f"dup{n}-short"] = (pushes[2 * 2:] + dup, GAS, FAIL)
            tall = pushes + f"60{n + 1:02x}"
            cases[f"swap{n}-top"] = (tall + swap + RET, GAS, ("success", left - 3, word(1)))
            # Drop n words to expose the bottom, which now holds the old top.
            cases[f"swap{n}-bottom"] = (tall + swap + "50" * n + RET, GAS,
                                        ("success", left - 3 - 2 * n, word(n + 1)))
            cases[f"swap{n}-short"] = (pushes + swap, GAS, FAIL)
            # Words between the two swapped ones stay put.
            if n > 1:
                cases[f"swap{n}-middle"] = (tall + swap + "50" + RET, GAS, ("success", left - 5, word(n)))
        self.check(cases)

    def test_stack_limit_and_gas(self):
        full = "5f" * 1024
        self.check({
            "dup-full": (full + "80", GAS, FAIL),
            "dup-to-limit": ("5f" * 1023 + "80", GAS, ("success", GAS - 2046 - 3, "0x")),
            "swap-full": (full + "9f", GAS, ("success", GAS - 2048 - 3, "0x")),
            "pc-full": (full + "58", GAS, FAIL),
            "gas-full": (full + "5a", GAS, FAIL),
            "jumpdest-full": (full + "5b", GAS, ("success", GAS - 2049, "0x")),
            "pop-full": (full + "50", GAS, ("success", GAS - 2050, "0x")),
            "pop-empty": ("50", GAS, FAIL),
            "dup-exact": ("5f80", 5, ("success", 0, "0x")),
            "dup-poor": ("5f80", 4, FAIL),
            "swap-exact": ("5f5f90", 7, ("success", 0, "0x")),
            "swap-poor": ("5f5f90", 6, FAIL),
            "pop-exact": ("5f50", 4, ("success", 0, "0x")),
            "pop-poor": ("5f50", 3, FAIL),
        })

    def test_pc_gas_jumpdest(self):
        self.check({
            "pc-zero": ("58" + RET, 15, ("success", 0, word(0))),
            "pc-after-push": ("61000050" + "58" + RET, 20, ("success", 0, word(4))),
            # GAS reports what is left after its own cost.
            "gas-value": ("5a" + RET, 1000, ("success", 985, word(998))),
            "gas-exact": ("5a", 2, ("success", 0, "0x")),
            "gas-poor": ("5a", 1, FAIL),
            "pc-poor": ("58", 1, FAIL),
            "jumpdest-exact": ("5b", 1, ("success", 0, "0x")),
            "jumpdest-poor": ("5b", 0, FAIL),
        })

    def test_jumps(self):
        self.check({
            # PUSH1 4 JUMP INVALID JUMPDEST PC
            "jump": ("600456fe5b58" + RET, 27, ("success", 0, word(5))),
            "jump-exact": ("6003565b", 12, ("success", 0, "0x")),
            "jump-poor": ("6003565b", 11, FAIL),
            "jump-empty": ("56", GAS, FAIL),
            "jump-not-dest": ("60035600", GAS, FAIL),
            "jump-end": ("600356", GAS, FAIL),
            "jump-past-end": ("60ff56", GAS, FAIL),
            "jump-push-data": ("600456605b00", GAS, FAIL),
            # 0x5b at 5 is PUSH2 data behind a byte that looks like PUSH1.
            "jump-nested-data": ("60055661605b00", GAS, FAIL),
            # Byte 4 looks like PUSH1 but is itself data, so the JUMPDEST at 5 is real.
            "jump-after-fake-push": ("60055660605b", 12, ("success", 0, "0x")),
            "jump-push32-last": ("602356" + "7f" + "00" * 31 + "5b", GAS, FAIL),
            "jump-push32-after": ("602456" + "7f" + "00" * 32 + "5b", 12, ("success", 0, "0x")),
            "jump-truncated-push": ("6004567f5b", GAS, FAIL),
            # Low limb is 34 + 1 = 35, a JUMPDEST. A higher limb must still reject it.
            **{f"jump-high-{b}": (push(35 | 1 << b) + "56" + "00" + "5b", GAS, FAIL) for b in (32, 64, 128, 192, 255)},
            "jump-low-35": (push(35) + "56" + "00" + "5b", 12, ("success", 0, "0x")),
            "jump-max": (push(MAX) + "56", GAS, FAIL),
            # PUSH1 cond PUSH1 6 JUMPI STOP JUMPDEST
            "jumpi-taken": ("6001600657" + "005b", 17, ("success", 0, "0x")),
            "jumpi-poor": ("60016006" + "57" + "005b", 16, FAIL),
            "jumpi-untaken": ("5f6005" + "57" + "00", 15, ("success", 0, "0x")),
            "jumpi-untaken-bad": ("5f" + push(MAX) + "57", 15, ("success", 0, "0x")),
            "jumpi-taken-bad": ("6001" + push(MAX) + "57", GAS, FAIL),
            "jumpi-high-condition": (push(MIN) + "6025" + "57" + "00" + "5b", 17, ("success", 0, "0x")),
            "jumpi-one": ("5f57", GAS, FAIL),
            # JUMPDEST PUSH0 JUMP costs 11 a turn, so gas always ends it.
            "loop-ends": ("5b5f56", 1_000_000, FAIL),
            # 0x10 >> 1 reaches zero after 5 turns of JUMPDEST PUSH1 SHR DUP1 PUSH1 JUMPI = 1+3+3+3+3+10.
            "loop-counts": ("6010" + "5b" + "60011c" + "80" + "6002" + "57", 3 + 5 * 23, ("success", 0, "0x")),
        })

    def test_jumps_in_the_largest_code_end(self):
        # Worst case for the destination check: PUSH-looking bytes all the way to the last JUMPDEST.
        # The filler is PUSH1 pairs. One byte more turns the JUMPDEST into data.
        self.check({"far": ("615ffa56" + "60" * (0x5ffa - 4) + "5b", 12, ("success", 0, "0x")),
                    "far-data": ("615ffb56" + "60" * (0x5ffb - 4) + "5b", GAS, FAIL)})

    def test_a_hostile_jump_loop_is_cheap(self):
        # 24,576 bytes. PUSH1 pairs fill the space up to the JUMPDEST at 0x5ff6, then:
        # JUMPDEST GAS PUSH2 0xffff LT PUSH2 0x5ff6 JUMPI, 22 gas a turn, while the gas left exceeds 0xffff.
        code = "615ff656" + "60" * (0x5ff6 - 4) + "5b5a61ffff10615ff657"
        self.assertEqual(len(code), 2 * 24576)
        left, turns = 3_000_000 - 11, 0
        while True:
            seen, left, turns = left - 3, left - 22, turns + 1
            if seen <= 0xffff: break
        self.assertGreater(turns, 130_000)
        row = json.dumps({"id": "x", "fork": "Osaka", "code": "0x" + code, "gas": 3_000_000}) + "\n"
        for engine, path in ENGINES.items():
            done = subprocess.run([path], input=row, text=True, capture_output=True, timeout=5)
            self.assertEqual(json.loads(done.stdout), {"id": "x", "status": "success", "gasLeft": left, "output": "0x"},
                             engine)

    def test_bit_literals(self):
        ones = MAX
        table = [
            (LT, 1, 2, 1), (LT, 2, 1, 0), (LT, 1, 1, 0), (LT, 1, MIN, 1), (GT, MIN, 1, 1), (GT, 1, 1, 0),
            (SLT, MIN, 0, 1), (SLT, ones, 0, 1), (SLT, 0, ones, 0), (SLT, MIN, MIN - 1, 1), (SLT, MIN, ones, 1),
            (SGT, 0, ones, 1), (SGT, MIN - 1, MIN, 1), (SGT, ones, MIN, 1), (SGT, ones, ones, 0),
            (EQ, ones, ones, 1), (EQ, 1 << 64, 0, 0), (EQ, 1 << 255, 0, 0),
            (BYTE, 0, 0xab << 248, 0xab), (BYTE, 31, 0xab, 0xab), (BYTE, 32, ones, 0), (BYTE, 1 << 64, ones, 0),
            (BYTE, 1 << 255, ones, 0),
            # EIP-145 examples.
            (SHL, 0, 1, 1), (SHL, 1, 1, 2), (SHL, 255, 1, MIN), (SHL, 256, 1, 0), (SHL, 257, 1, 0),
            (SHL, 1, ones, ones - 1), (SHL, 255, ones, MIN), (SHL, 256, ones, 0),
            (SHR, 1, 1, 0), (SHR, 1, MIN, 1 << 254), (SHR, 255, MIN, 1), (SHR, 256, MIN, 0), (SHR, 255, ones, 1),
            (SAR, 1, MIN, 3 << 254), (SAR, 255, MIN, ones), (SAR, 256, MIN, ones), (SAR, 257, MIN, ones),
            (SAR, 254, 1 << 254, 1), (SAR, 255, MIN - 1, 0), (SAR, 256, MIN - 1, 0),
            *((op, 1 << 64, MIN, r) for op, r in ((SHL, 0), (SHR, 0), (SAR, ones))),
            *((op, 1 << 255, MIN, r) for op, r in ((SHL, 0), (SHR, 0), (SAR, ones))),
        ]
        self.check({f"{i}-{op:02x}": (binary(op, x, y), 22, ("success", 0, word(r)))
                    for i, (op, x, y, r) in enumerate(table)})

    def test_iszero(self):
        self.check({str(b): (push(v) + "15" + RET, 19, ("success", 0, word(r)))
                    for b, v, r in [("zero", 0, 1), *((b, 1 << b, 0) for b in (0, 63, 64, 128, 192, 255))]})

    def test_bit_operands_against_python(self):
        rng = random.Random(19)
        edge = [0, 1, MAX, MIN, MIN - 1, 1 << 64, 1 << 128, 1 << 192, (1 << 64) - 1, (1 << 192) - 1]
        cases = {}
        for op in (LT, GT, SLT, SGT, EQ, AND, OR, XOR):
            pairs = [(x, y) for x in edge for y in edge] + [(rng.getrandbits(256), rng.getrandbits(256)) for _ in range(20)]
            for x, y in pairs:
                cases[f"{op:02x}-{x:x}-{y:x}"] = (binary(op, x, y), GAS, ("success", GAS - 22, word(expected(op, x, y))))
        for op, top in ((BYTE, 40), (SHL, 260), (SHR, 260), (SAR, 260)):
            for x in range(top):
                y = rng.getrandbits(256) | (x & 1) << 255
                cases[f"{op:02x}-{x}"] = (binary(op, x, y), GAS, ("success", GAS - 22, word(expected(op, x, y))))
        self.check(cases)

    def test_bit_heights_and_gas(self):
        cases = {}
        for op in (*range(0x10, 0x19), *range(0x1a, 0x1e)):
            need = 1 if op == ISZERO else 2
            cases[f"{op:02x}-exact"] = ("5f" * need + f"{op:02x}", 2 * need + 3, ("success", 0, "0x"))
            cases[f"{op:02x}-poor"] = ("5f" * need + f"{op:02x}", 2 * need + 2, FAIL)
            cases[f"{op:02x}-short"] = ("5f" * (need - 1) + f"{op:02x}", GAS, FAIL)
        self.check(cases)


if __name__ == "__main__":
    unittest.main()
