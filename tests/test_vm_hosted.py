"""Hosted frames run natively through the public Blood API. Set BEVM_HOSTED to the built hosted.cli.main.

Gas is derived by hand from EIP-2929, EIP-3529, EIP-1153 and the Yellow Paper tiers. REVM does not run these rows.
  effects: SSTORE 1 to 0, cold (4 + 5000), TSTORE (5 + 100), LOG0 (4 + 375) = 5488, refund 4800
  load: PUSH0 SLOAD cold 2102, return one word 13 = 2115
  again: effects with the slot still warm from the load that succeeded, 5488 - 2100 = 3388
  next: SELFBALANCE 5, return one word 13 = 18
  prague: SSTORE 0 to NUMBER, cold (4 + 22100), SLOAD warm 102, return one word 13 = 22219

Nested calls, one fresh state each unless noted, 100000 gas unless noted. Sums use EIP-150, 2929, 1153 and 214.
Root 0xaa has balance 9. 0xbb has balance 1 and runs effects (5488). 0xbd does the same, then reverts (5492).
  A value-1 call pays 17 for pushes and 2600 + 9000. The callee also gets 2300 that the caller did not pay.
  commit: 100000 - 11617 + 2300 - 5488 - 13 = 85182
  revert: the same with 5492 = 85178
  retry: revert without the return, 85191. Again with a warm target, 17 + 9100, and a cold slot: + 2300 - 5492 - 13 = 72869
  repeat: commit without the return, 85195. Again, - 9117 + 2300 - 588 (slot warm and unchanged) - 13 = 77777
  outer_revert: 85195 - 4 = 85191. outer_after, same state: BALANCE cold 2603, return one word 13 = 2616
  static: 100000 - 14 - 2600 - 65535 (all of the callee's gas) - 13 = 31838
  static_deep: root 15 + 3 + 2600, then 65535 to 0xdd. It pays 2616, loses 61936 of 62919, pays 13 and gives back 970.
    100000 - 2618 - 65535 + 970 - 5 = 32812. The output is the flag 0xdd got.
  output: 100000 - 14 - 2600 - 16 - 19 = 97351
  poor: value 10. 100000 - 11617 + 2300 - 13 = 90670
  stipend: gas operand 0, 16 + 11600 = 11616 paid, 2300 back. new_account: 25000 more
  depth: 10^12 gas. 1025 frames of 210 + 114, and 2500 more for the cold first call = 334600
  unsupported: a good call, then one to precompile 1
  limit_*: call data and twice the 11 code bytes against 256 MiB. A call is 16 + 2600, a warm one 16 + 100.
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
UNDONE = "balance=9/1 slot=1/1 transient=0/0 logs=0 refund=0"
CALLS = [
    ("commit", "Halt.Return", f"gas=85182 output={1:064x} balance=8/2 slot=1/0 transient=0/5 logs=1 refund=4800"),
    ("revert", "Halt.Return", f"gas=85178 output={0:064x} {UNDONE}"),
    ("retry", "Halt.Return", f"gas=72869 output={0:064x} {UNDONE}"),
    ("repeat", "Halt.Return", f"gas=77777 output={1:064x} balance=7/3 slot=1/0 transient=0/5 logs=2 refund=4800"),
    ("outer_revert", "Halt.Revert", f"gas=85191 output= {UNDONE}"),
    ("outer_after", "Halt.Return", f"gas=0 output={1:064x} {UNDONE}"),
    ("static", "Halt.Return", f"gas=31838 output={0:064x} {UNDONE}"),
    ("static_deep", "Halt.Return", f"gas=32812 output={0:064x} {UNDONE}"),
    ("output", "Halt.Return", f"gas=97351 output={0x2a:064x} {UNDONE}"),
    ("poor", "Halt.Return", f"gas=90670 output={0:064x} {UNDONE}"),
    ("stipend", "Halt.Stop", "gas=2300 output= balance=8/1 slot=1/1 transient=0/0 logs=0 refund=0"),
    ("new_account", "Halt.Stop", "gas=2300 output= balance=8/1 slot=1/1 transient=0/0 logs=0 refund=0"),
    ("depth", "Halt.Stop", "gas=999999665400 output= balance=9/1 slot=1/1 transient=1025/0 logs=0 refund=0"),
    ("unsupported", "Halt.Unsupported", f"gas=0 output= {UNDONE}"),
    ("limit_at", "Halt.Stop", f"gas=97384 output= {UNDONE}"),
    ("limit_over", "Halt.Unsupported", f"gas=0 output= {UNDONE}"),
    ("limit_again", "Halt.Stop", f"gas=97268 output= {UNDONE}"),
]
EXPECTED += [("call_" + name, halt, rest) for name, halt, rest in CALLS]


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
