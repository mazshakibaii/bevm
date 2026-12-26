"""Compare the vector command with go-ethereum's published vectors, and with gas and encoding rules from the EIPs."""

import hashlib
import json
import os
import pathlib
import resource
import subprocess
import sys

COMMIT = "b9f3a3d964ed3d31e710ec7dd66da9181477ecb2"  # go-ethereum v1.16.7
URL = f"https://raw.githubusercontent.com/ethereum/go-ethereum/{COMMIT}/core/vm/testdata/precompiles/"
DIGEST = "3fd6b2328a5e61ac6726af9ae80dd689541f192690ad92575b478130edbbcf6e"  # Of all the files below, in order.
FILES = {
    "pointEvaluation": 10,
    "blsG1Add": 11, "blsG1Mul": 12, "blsG1MultiExp": 12, "blsG2Add": 13, "blsG2Mul": 14, "blsG2MultiExp": 14,
    "blsPairing": 15, "blsMapG1": 16, "blsMapG2": 17,
    "fail-blsG1Add": 11, "fail-blsG1Mul": 12, "fail-blsG1MultiExp": 12, "fail-blsG2Add": 13, "fail-blsG2Mul": 14,
    "fail-blsG2MultiExp": 14, "fail-blsPairing": 15, "fail-blsMapG1": 16, "fail-blsMapG2": 17,
}
P = 0x1A0111EA397FE69A4B1BA7B6434BACD764774B84F38512BF6730D2A0F6B0F6241EABFFFEB153FFFFB9FEFFFFFFFFAAAB
R = 0x73EDA753299D7D483339D80809A1D80553BDA402FFFE5BFEFFFFFFFF00000001
# Gas for k = 128 and above, from the EIP-2537 discounts 519 and 524.
MSM = {12: (160, 12000, 519), 14: (288, 22500, 524)}


def load():
    """The pinned vectors, from the directory BEVM_VECTORS if it has them. Otherwise download them, and keep them there."""
    kept = {name: pathlib.Path(os.environ.get("BEVM_VECTORS", ""), name + ".json") for name in FILES}
    raw = {}
    if "BEVM_VECTORS" in os.environ and all(path.is_file() for path in kept.values()):
        raw = {name: path.read_bytes() for name, path in kept.items()}
    if hashlib.sha256(b"".join(raw.values())).hexdigest() != DIGEST:
        raw = {name: subprocess.check_output(["curl", "-fsSL", "--retry", "3", URL + name + ".json"]) for name in FILES}
        digest = hashlib.sha256(b"".join(raw.values())).hexdigest()
        if digest != DIGEST:
            sys.exit(f"vectors are not the pinned ones: {digest}")
        if "BEVM_VECTORS" in os.environ:
            for name, path in kept.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw[name])
    return {name: json.loads(data) for name, data in raw.items()}


def cases():
    out = []

    def add(name, address, gas, data, want):
        out.append((name, address, gas, data, want))

    vectors = load()
    for file, address in FILES.items():
        for v in vectors[file]:
            if file.startswith("fail-"):
                add(v["Name"], address, 10**7, v["Input"], "halted")
                continue
            done = f"{v['Gas']} {v['Expected']}"
            add(v["Name"], address, v["Gas"], v["Input"], done)
            add(v["Name"] + " spare gas", address, v["Gas"] + 7, v["Input"], done)
            add(v["Name"] + " one gas short", address, v["Gas"] - 1, v["Input"], "halted")
            add(v["Name"] + " one byte short", address, 10**7, v["Input"][:-2], "halted")
            add(v["Name"] + " one byte long", address, 10**7, v["Input"] + "00", "halted")

    kzg = vectors["pointEvaluation"][0]["Input"]
    for name, at in (("version", 0), ("hash", 31), ("z", 63), ("y", 95), ("commitment", 143), ("proof", 191)):
        bad = bytearray.fromhex(kzg)
        bad[at] ^= 1
        add("kzg wrong " + name, 10, 50000, bad.hex(), "halted")
    for name, at in (("z", 32), ("y", 64)):
        bad = bytearray.fromhex(kzg)
        bad[at:at + 32] = R.to_bytes(32, "big")
        add(f"kzg {name} is the group order", 10, 50000, bad.hex(), "halted")

    # Every field element of an input at infinity, unreduced or with a padding byte set.
    for address, size, scalar in ((11, 256, ()), (12, 160, (128,)), (13, 512, ()), (14, 288, (256,)), (15, 384, ()), (16, 64, ()), (17, 128, ())):
        for at in range(0, size, 64):
            if at in scalar:
                continue
            for name, element in (("p", P.to_bytes(64, "big")), ("padding", b"\1" + bytes(63)), ("last padding", bytes(15) + b"\1" + bytes(48))):
                bad = bytearray(size)
                bad[at:at + 64] = element
                add(f"{address} {name} at {at}", address, 10**7, bad.hex(), "halted")

    # Infinity, zero and unreduced scalars.
    g1, g2 = (vectors[f][0]["Input"] for f in ("blsG1Mul", "blsG2Mul"))
    g1, g2 = g1[:256], g2[:512]
    add("G1 0+0", 11, 375, "00" * 256, "375 " + "00" * 128)
    add("G2 0+0", 13, 600, "00" * 512, "600 " + "00" * 256)
    for address, point, cost in ((12, g1, 12000), (14, g2, 22500)):
        zero = "00" * (len(point) // 2)
        for name, p, k, want in (
            ("infinity", zero, 5, zero), ("zero scalar", point, 0, zero), ("scalar r", point, R, zero),
            ("scalar r+1", point, R + 1, point),
        ):
            add(f"{address} {name}", address, cost, p + f"{k:064x}", f"{cost} {want}")
        size, cost, discount = MSM[address]
        for k in (128, 129, 300):
            gas = k * cost * discount // 1000
            row = point + f"{1:064x}"
            add(f"{address} {k} terms short", address, gas - 1, row * k, "halted")
            # 1 and r-1 cancel. An odd count leaves one point.
            pair = row + point + f"{R - 1:064x}"
            add(f"{address} {k} terms", address, gas, pair * (k // 2) + row * (k % 2), f"{gas} {point if k % 2 else zero}")
    add("pairing at infinity", 15, 70300, "00" * 384, f"70300 {1:064x}")
    add("pairing G1 at infinity", 15, 70300, "00" * 128 + g2, f"70300 {1:064x}")
    add("pairing of generators", 15, 70300, g1 + g2, f"70300 {0:064x}")
    add("address 18", 18, 10**7, "00" * 64, "fault")
    return out


def starved(program, call):
    """Replies to one valid proof as memory grows. The trusted setup must fail as a fault, never as a halt."""
    replies = set()
    for size in range(8 << 20, 32 << 20, 512 << 10):
        run = subprocess.run([program], input=call, capture_output=True, text=True, env={}, timeout=60,
                             preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (size, size)))
        if run.returncode == 0:
            replies.add(run.stdout.split(" ")[0].strip())
        if "50000" in replies:
            break
    return replies


def main():
    rows = cases()
    text = "".join(f"{address} {gas} {data}\n" for _, address, gas, data, _ in rows)
    # An empty environment: the program must need nothing from the host.
    run = subprocess.run([sys.argv[1]], input=text, capture_output=True, text=True, env={}, timeout=600)
    got = run.stdout.splitlines()
    if run.returncode or len(got) != len(rows):
        sys.exit(f"exit {run.returncode}, {len(got)} replies to {len(rows)} calls\n{run.stderr[-2000:]}")
    bad = [(row, g) for row, g in zip(rows, got) if g != row[4]]
    for (name, address, gas, _, want), g in bad[:10]:
        print(f"{address:#x} {name} with {gas} gas: {g[:90]}, not {want[:90]}", file=sys.stderr)
    for address in range(10, 18):
        mine = [i for i, row in enumerate(rows) if row[1] == address]
        print(f"{address:#04x}: {sum(got[i] == rows[i][4] for i in mine)} / {len(mine)}")
    print(f"{len(rows) - len(bad)} / {len(rows)} calls agree")
    if bad:
        return 1
    low = starved(sys.argv[1], text.splitlines()[0] + "\n")
    if low != {"fault", "50000"}:
        sys.exit(f"a proof without enough memory: {sorted(low)}, not a fault")
    print(f"ok {len(rows) + 1} passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
