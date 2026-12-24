"""Hosted frames run natively through the public Blood API. Set BEVM_HOSTED to the built hosted.cli.main.

Gas is derived by hand from EIP-2929, EIP-3529, EIP-1153 and the Yellow Paper tiers. REVM does not run these rows.
  effects: SSTORE 1 to 0, cold (4 + 5000), TSTORE (5 + 100), LOG0 (4 + 375) = 5488, refund 4800
  load: PUSH0 SLOAD cold 2102, return one word 13 = 2115
  again: effects with the slot still warm from the load that succeeded, 5488 - 2100 = 3388
  next: SELFBALANCE 5, return one word 13 = 18
  prague: SSTORE 0 to NUMBER, cold (4 + 22100), SLOAD warm 102, return one word 13 = 22219
"""
import os
import subprocess
import unittest

HOSTED = os.environ.get("BEVM_HOSTED")
CLEAN = "slot=1/1 transient=0 logs=0 refund=0"
EXPECTED = [
    ("static", "Halt.StaticViolation", f"gas=0 output= {CLEAN}"),
    ("short", "Halt.OutOfGas", f"gas=0 output= {CLEAN}"),
    ("exact", "Halt.Stop", "gas=0 output= slot=1/0 transient=5 logs=1 refund=4800"),
    ("undone", "Halt.Return", f"gas=0 output={1:064x} {CLEAN}"),
    ("missing", "Halt.Unsupported", CLEAN),
    ("again", "Halt.Stop", "gas=6612 output= slot=1/0 transient=5 logs=1 refund=4800"),
    ("next", "Halt.Return", f"gas=9982 output={7:064x} slot=0/0 transient=0 logs=0 refund=0"),
    ("prague_clz", "Halt.InvalidOpcode", "gas=0 output= slot=0/0 transient=0 logs=0 refund=0"),
    ("prague", "Halt.Return", f"gas=0 output={1000:064x} slot=0/1000 transient=0 logs=0 refund=0"),
]


@unittest.skipUnless(HOSTED, "set BEVM_HOSTED")
class Hosted(unittest.TestCase):
    def test_every_line(self):
        done = subprocess.run([HOSTED], text=True, capture_output=True, timeout=10)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        lines = done.stdout.splitlines()
        self.assertEqual(len(lines), len(EXPECTED))
        for line, (name, halt, rest) in zip(lines, EXPECTED):
            with self.subTest(name):
                self.assertTrue(line.startswith(f"{name} {halt}"), line)
                self.assertTrue(line.endswith(f" {rest}"), line)


if __name__ == "__main__":
    unittest.main()
