"""Paired timings of the pure Blood precompiles (A) against the linked native ones (B), in one program.

Usage: taskset -c 3 python3 -B measure.py BUILD_DIR NEW_OUT.json, or measure.py BUILD_DIR --check to compare answers only.
BUILD_DIR comes from build.sh. Expected answers are from hashlib, Python's pow, EIP-152 and
ethereum/execution-spec-tests v5.4.0.

Rule, with the pairs, floor and control of experiments/workloads/RULE.md: 36 pairs per case in alternating order, a new
process per batch, pinned to one quiet CPU.
A pilot sets one count per case for about 85 ms on the faster side, and a batch under 50 ms makes the case `recalibrate`.
The native side runs against itself first. A case whose 95% interval there leaves 0.95 to 1.05 is `noisy` and supports no
claim. No pair is dropped, every case is published, and the statistics are those of the frozen kit.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


kit = load("kit_bench", "parity/tools/bench.py")
earlier = load("runtime_run", "experiments/comparison/runtime/run.py")  # its idle check. Runs nothing.
PAIRS = 36
TARGET_NS = 85_000_000


def case(name, address, data, price, output):
    return {"id": name, "address": address, "fork": "Osaka", "code": data.hex(), "gas": 1_000_000,
            "expected": {"status": "success", "gasLeft": 1_000_000 - price, "output": "0x" + output.hex()}}


def cases():
    found = []
    for size in (32, 128, 4096):
        data, words = bytes(i % 251 for i in range(size)), size // 32
        found += [case(f"sha256-{size}", 2, data, 60 + 12 * words, hashlib.sha256(data).digest()),
                  case(f"ripemd160-{size}", 3, data, 600 + 120 * words, bytes(12) + hashlib.new("ripemd160", data).digest()),
                  case(f"identity-{size}", 4, data, 15 + 3 * words, data)]
    # EIP-152 vector 5, the one block of BLAKE2b("abc"), and `valid-rounds-1024` of the execution spec tests.
    state = bytes.fromhex("48c9bdf267e6096a3ba7ca8485ae67bb2bf894fe72f36e3cf1361d5f3af54fa5"
                          "d182e6ad7f520e511f6c3e2b8c68059b6bbd41fbabd9831f79217e1319cde05b")
    block = state + b"abc".ljust(128, b"\0") + (3).to_bytes(16, "little") + b"\1"
    for rounds, output in ((12, hashlib.blake2b(b"abc").digest()),
                           (1024, bytes.fromhex("689419d2bf32b5a9901a2c733b9946727026a60d8773117eabb35f04a52cdcf1"
                                                "b8fb4473454cf03d46c36a10b3f784aae4dc80a24424960e66a8ad5a8c2bfb30"))):
        found.append(case(f"blake2f-{rounds}", 9, rounds.to_bytes(4, "big") + block, rounds, output))
    # MODEXP with moduli that fill their size, and the price of EIP-7883 for these shapes.
    rng = random.Random(5)
    for size in (32, 256):
        for parity, last in (("odd", b"\xff"), ("even", b"\xfe")):
            for name, exponent in (("65537", b"\1\0\1"), ("256bit", b"\xff" * 32)):
                base, modulus = rng.randbytes(size), b"\xff" + rng.randbytes(size - 2) + last
                data = b"".join(len(x).to_bytes(32, "big") for x in (base, exponent, modulus)) + base + exponent + modulus
                each = 16 if size == 32 else 2 * (size // 8) ** 2
                price = max(500, each * (int.from_bytes(exponent, "big").bit_length() - 1))
                output = pow(*(int.from_bytes(x, "big") for x in (base, exponent, modulus))).to_bytes(size, "big")
                found.append(case(f"modexp-{size}-{parity}-{name}", 5, data, price, output))
    return found


def ask(exe, backend, x, count):
    row = kit.sample(exe, {**kit.request(x, count, max(20, count // 20)), "address": x["address"], "backend": backend})
    kit.validate(row, x, count)
    return row


def compare(exe, a, b, counts, mode):
    rows = {x["id"]: [] for x in cases()}
    for i in range(PAIRS):
        for x in cases():
            row = {"pair": i, "case": x["id"], "order": "AB" if i % 2 == 0 else "BA"}
            for side in row["order"]:
                row[side] = ask(exe, a if side == "A" else b, x, counts[x["id"]])
            rows[x["id"]].append(row)
    found = {x["id"]: kit.analyse(rows[x["id"]], [x], PAIRS, counts[x["id"]], mode)["cases"][x["id"]] for x in cases()}
    return {"cases": found, "batches_ns": {k: [[r["A"]["elapsedNs"], r["B"]["elapsedNs"]] for r in v] for k, v in rows.items()}}


def main():
    build, out = Path(sys.argv[1]).resolve(), sys.argv[2]
    exe = build / "hash-bench"
    if out == "--check":
        for x in cases():
            for backend in ("pure", "native"):
                ask(exe, backend, x, 1)
        print(f"ok {len(cases())} cases give the published answers on both backends")
        return 0
    out = Path(out)
    kit.check(not out.exists(), f"{out} exists")
    commit = (build / "COMMIT").read_text().strip()
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
    sources = ("core", "adapters/bench/blood", "standalone/bevm_native", "experiments/pure-hashes")
    kit.check(not git("status", "--porcelain", "--", *sources), "Commit the code first")
    kit.check(not git("diff", commit, "--", *sources), "Build the current commit first")
    cores = os.sched_getaffinity(0)
    kit.check(len(cores) == 1, "Pin one CPU with taskset")
    core, digest = f"cpu{min(cores)}", kit.digest(exe)
    quiet = earlier.quiet(core)
    counts = {}
    for x in cases():
        n = 20
        while (t := min(ask(exe, side, x, n)["elapsedNs"] for side in ("pure", "native", "pure", "native"))) < 5_000_000:
            n *= 8
        counts[x["id"]] = round(n * TARGET_NS / t)
    before = earlier.ticks()
    aa = compare(exe, "native", "native", counts, "AA")
    ab = compare(exe, "pure", "native", counts, "AB")
    after = earlier.ticks()
    kit.check(digest == kit.digest(exe), "The binary changed")
    # The control decides whether a case supports a claim.
    verdicts = {k: aa["cases"][k]["assessment"] if aa["cases"][k]["assessment"] != "noise-ok" else v["assessment"]
                for k, v in ab["cases"].items()}
    cpu = next(line.split(":")[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("model name"))
    kit.write_json(out, {"meaning": "A is pure Blood, B is the linked library. A ratio above 1 means pure Blood takes longer.",
                         "commit": commit, "hash": digest, "cpu": cpu, "kernel": platform.release(), "core": core,
                         "busyBefore": quiet, "busyDuring": earlier.busy(before, after), "pairs": PAIRS, "counts": counts,
                         "verdicts": verdicts, "control": aa, "comparison": ab})
    for name, x in ab["cases"].items():
        print(f"{name:24} {verdicts[name]:12} pure/native {x['pairedMedianRatio']:.3f} "
              f"[{x['bootstrap95'][0]:.3f}, {x['bootstrap95'][1]:.3f}]")
    return int(any(v != "screen-only" for v in verdicts.values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        sys.exit(f"No valid comparison. {error}")
