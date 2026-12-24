"""V10, V11 and V14 at the JSONL seam: memory, copies, hashing and buffer opcodes.

Expected values are literals worked out from the Yellow Paper, EIP-211 and EIP-5656, plus published Keccak-256 vectors.
Set BEVM_FRAME and REVM_FRAME to run each engine. Without them the checks skip.
The JSONL frame has no calldata or return data, so nonempty buffers are covered in core/bevm/memory_tests.blood.
"""
import json
import os
import subprocess
import unittest

ENGINES = {"bevm": os.environ.get("BEVM_FRAME"), "revm": os.environ.get("REVM_FRAME")}
MAX = "7f" + "ff" * 32
# 2^64, one past the largest u64.
WIDE = "6801" + "00" * 8
COUNT = bytes(range(1, 33)).hex()
# MSIZE, then return the top word. 12 gas once memory holds a word, 15 when it is empty.
MSIZE = "595f5260205ff3"
TOP = "5f5260205ff3"


def word(n):
    return f"{n:064x}"


# id: (code, exact gas, output). One gas less must fail.
EXACT = {
    "mload-zero": ("5f51", 8, ""),
    "mload-value": (f"7f{COUNT}5f525f515f5260205ff3", 26, COUNT),
    "mload-unaligned": (f"7f{COUNT}5f52600151{TOP}", 30, COUNT[2:] + "00"),
    "mload-33-msize": ("602151" + MSIZE, 27, word(96)),
    "mstore8-low-byte": ("61abcd5f5360015ff3", 16, "cd"),
    "mstore8-31-msize": ("5f601f53" + MSIZE, 23, word(32)),
    "mstore8-32-msize": ("5f602053" + MSIZE, 26, word(64)),
    "mstore8-33-msize": ("5f602153" + MSIZE, 26, word(64)),
    # 1025 words: 3 * 1025 + 1025 * 1025 // 512.
    "mstore8-quadratic": ("5f61800053", 2 + 3 + 3 + 5127, ""),
    "msize-empty": (MSIZE, 15, word(0)),
    "mcopy-forward-overlap": (f"7f{COUNT}5f52601f5f60015e60205ff3", 30, "01" + COUNT[:62]),
    "mcopy-backward-overlap": (f"7f{COUNT}5f52601f60015f5e60205ff3", 30, COUNT[2:] + "20"),
    "mcopy-same-place": (f"7f{COUNT}5f5260205f5f5e60205ff3", 29, COUNT),
    "mcopy-source-grows": ("600160205f5e" + MSIZE, 32, word(64)),
    "mcopy-target-grows": ("60015f60205e" + MSIZE, 32, word(64)),
    "mcopy-zero-huge": (f"5f{MAX}{MAX}5e" + MSIZE, 26, word(0)),
    "calldataload-empty": ("5f35" + TOP, 18, word(0)),
    "calldataload-huge": (MAX + "35" + TOP, 19, word(0)),
    "calldatasize-empty": ("36" + TOP, 15, word(0)),
    "calldatacopy-33": ("60215f5f37" + MSIZE, 34, word(64)),
    "calldatacopy-clears": (f"60ff5f536001{MAX}5f3760015ff3", 30, "00"),
    "calldatacopy-zero-huge": (f"5f{MAX}{MAX}37" + MSIZE, 26, word(0)),
    "codesize": ("38" + TOP, 15, word(7)),
    "codecopy-pads": ("602060025f3960205ff3", 22, "60025f3960205ff3" + "00" * 24),
    "codecopy-past-2^64": (f"60ff5f536001{WIDE}5f3960015ff3", 30, "00"),
    "codecopy-zero-huge": (f"5f{MAX}{MAX}39" + MSIZE, 26, word(0)),
    "returndatasize-empty": ("3d" + TOP, 15, word(0)),
    "returndatacopy-zero": ("5f5f5f3e", 9, ""),
    "returndatacopy-zero-huge-target": (f"5f5f{MAX}3e" + MSIZE, 25, word(0)),
    "keccak-empty": ("5f5f20" + TOP, 47, "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
    "keccak-empty-huge": (f"5f{MAX}20" + MSIZE, 50, word(0)),
    "keccak-zero-word": ("60205f20" + TOP, 54, "290decd9548b62a8d60345a988386fc84ba6bc95484008f6362f93160ef3e563"),
}
# Exceptional with any gas a u64 can hold.
FAULTS = {
    "returndatacopy-one": "60015f5f3e",
    "returndatacopy-zero-past-end": "5f60015f3e",
    "returndatacopy-zero-huge-source": f"5f{MAX}5f3e",
    "returndatacopy-huge-size": f"{MAX}5f5f3e",
    "mload-huge": MAX + "51",
    "mload-wide": WIDE + "51",
    "mstore8-huge": f"5f{MAX}53",
    "mcopy-huge-source": f"6001{MAX}5f5e",
    "mcopy-huge-target": f"60015f{MAX}5e",
    "mcopy-huge-size": f"{MAX}5f5f5e",
    "calldatacopy-huge-size": f"{MAX}5f5f37",
    "codecopy-u64-size": "67" + "ff" * 8 + "5f5f39",
    "keccak-huge-size": f"{MAX}5f20",
    **{f"underflow-{op}": "5f" * n + op for op, n in
       {"20": 1, "35": 0, "37": 2, "39": 2, "3e": 2, "51": 0, "53": 1, "5e": 2}.items()},
}

# The pinned REVM adapter dies with SIGSEGV here when the budget is 2^64 - 1. A crash is not a result, so REVM skips it.
REVM_CRASHES = {"codecopy-u64-size"}


def cases():
    for fork in ("Prague", "Osaka"):
        for name, (code, gas, output) in EXACT.items():
            yield f"{fork}/{name}", fork, code, gas, ("success", 0, "0x" + output)
            yield f"{fork}/{name}/short", fork, code, gas - 1, ("exception", 0, "0x")
        for name, code in FAULTS.items():
            yield f"{fork}/{name}", fork, code, 2**64 - 1, ("exception", 0, "0x")


class Memory(unittest.TestCase):
    def run_engine(self, engine):
        path = ENGINES[engine]
        if not path:
            self.skipTest(f"{engine.upper()}_FRAME is not set")
        want = {name: rest for name, *rest in cases()
                if engine != "revm" or name.split("/")[1] not in REVM_CRASHES}
        frames = "".join(json.dumps({"id": name, "fork": fork, "code": "0x" + code, "gas": gas}) + "\n"
                         for name, (fork, code, gas, _) in want.items())
        done = subprocess.run([path], input=frames, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = {r["id"]: r for r in map(json.loads, done.stdout.splitlines())}
        self.assertEqual(set(rows), set(want))
        for name, (*_, expected) in want.items():
            with self.subTest(case=name):
                got = rows[name]
                self.assertEqual((got["status"], got.get("gasLeft"), got.get("output")), expected)

    def test_bevm(self):
        self.run_engine("bevm")

    def test_revm(self):
        self.run_engine("revm")


if __name__ == "__main__":
    unittest.main()
