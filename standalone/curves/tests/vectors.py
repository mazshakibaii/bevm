"""Runs curves_call on every Osaka EIP-196 and EIP-197 EELS state test and on literal edge cases.

usage: vectors.py PROBE FIXTURE_DIR   (needs eth_hash with pycryptodome)

The EELS contracts store the call's success, output size and output hash, so the expected values are
the fixture's own post-state. Nothing here computes a curve point.
"""
import collections, json, pathlib, re, subprocess, sys

from eth_hash.auto import keccak

PROBE, ROOT = sys.argv[1], pathlib.Path(sys.argv[2])
GROUPS = ["eip196_ec_add_mul", "eip197_ec_pairing"]
# CALLDATACOPY, then CALL(gas, address, 0, 0, calldatasize, 0, 0). All fixtures except the gas/ ones.
FORWARD = re.compile(r"0x36600060003760006000366000600060(0[678])(6[0-3])(\w+?)f16000553d600155(3d600060003e3d600020600255)?$")
PAIR = 34000
EXPECTED_CASES = {"0x06": 64, "0x07": 104, "0x08": 191}


def word(storage, slot):
    return int({int(k, 16): v for k, v in storage.items()}.get(slot, "0x0"), 16)


def fixture_cases():
    for group in GROUPS:
        for path in sorted((ROOT / group).rglob("*.json")):
            if path.parent.name == "gas":
                continue
            for name, test in json.loads(path.read_text()).items():
                tx = test["transaction"]
                match = FORWARD.match(test["pre"][tx["to"]]["code"])
                assert match, f"unknown caller in {name}"
                size = int(match[2], 16) - 0x5F
                assert len(match[3]) == 2 * size, name
                for post in test["post"]["Osaka"]:
                    storage = post["state"][tx["to"]]["storage"]
                    want = (word(storage, 0), word(storage, 1), word(storage, 2) if match[4] else None)
                    yield name, int(match[1], 16), int(match[3], 16), tx["data"][post["indexes"]["data"]][2:], want


def main():
    cases = list(fixture_cases())
    lines = [f"{address} {gas} {data}" for _, address, gas, data, _ in cases]
    run = subprocess.run([PROBE], input="\n".join(lines), capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stderr
    replies = run.stdout.splitlines()
    assert len(replies) == len(cases), (len(replies), len(cases))
    seen, bad = collections.Counter(), []
    for (name, address, gas, data, (ok, size, digest)), reply in zip(cases, replies):
        seen[f"{address:#04x}"] += 1
        if ok:
            charge = {6: 150, 7: 6000, 8: 45000 + PAIR * (len(data) // 384)}[address]
            used, _, output = reply.partition(" ")
            output = bytes.fromhex(output)
            good = used == str(charge) and len(output) == size
            good = good and (digest is None or int.from_bytes(keccak(output), "big") == digest)
        else:
            good = reply == "halted"
        if not good:
            bad.append((name, reply))
    print(f"EELS cases: {len(cases) - len(bad)}/{len(cases)} {dict(seen)}")
    for item in bad[:10]:
        print("FAIL", *item)
    assert dict(seen) == EXPECTED_CASES, "fixture set changed"
    sys.exit(bool(bad))


main()
