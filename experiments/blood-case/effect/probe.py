#!/usr/bin/env python3
"""Probe Blood 0.0.21 clock purity. Usage: probe.py [--require-safe] (run from anywhere).

Default: exit 0 if the stages match EXPECTED. --require-safe: exit 1 unless
`blood check` rejects every clock mutant (the property we would like).
"""
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BLOOD = ROOT / ".toolchains/blood-0.0.21-linux-x86_64/blood"
SLOT = 1_700_000_000  # Worked by hand: the frame stores the supplied time, unchanged.
# Mitigation probe: call the helper from a contract so the purity rule covers its body.
GATE = ("pub fn stamp(time: u64) -> u64 requires derive(time) >= time {\n    derive(time)\n}\n\n"
        "fn derive(time: u64) -> u64 {\n    time + %s\n}")
CASES = {  # helper.stamp, a dependency with caps: [] and no `needs`
    "valid": "pub fn stamp(time: u64) -> u64 {\n    time\n}",
    "sys_clock": "pub fn stamp(time: u64) -> u64 {\n    time + std.sys.Clock.now()\n}",
    "perf_now": "pub fn stamp(time: u64) -> u64 {\n    time + std.perf.now_ns()\n}",
    "wait_clock": "pub fn stamp(time: u64) -> u64 {\n    time + std.sync.wait_clock_ns()\n}",
    # Novel: contract clauses are documented as pure.
    "contract": "pub fn stamp(time: u64) -> u64 requires std.perf.now_ns() < time {\n    time\n}",
    "valid_contract": GATE % "0",
    "contract_perf": GATE % "std.perf.now_ns()",
    "contract_wait": GATE % "std.sync.wait_clock_ns()",
}
TEST = """namespace frame

test "stores the supplied time" {
    provide { host.Host.Memory(5, 1_700_000_000) } {
        execute()
        assert host.Host.load() == 1_700_000_000
    }
}
"""
# check, lint, VM test, native test, build, state
REFUSED = (1, 1, 2, 2, 1, "not_built")
EXPECTED = {
    "valid": (0, 0, 2, 0, 0, "right/right"),
    "sys_clock": REFUSED,
    "perf_now": (0, 0, 2, 1, 0, "WRONG/WRONG"),
    "wait_clock": (0, 0, 0, 2, 0, "WRONG/WRONG"),
    "contract": REFUSED,
    "valid_contract": (0, 0, 2, 0, 0, "right/right"),
    "contract_perf": REFUSED,
    "contract_wait": REFUSED,
}

def probe(name, body, work):
    tree = work / name
    shutil.copytree(ROOT / "experiments/controls/blood", tree)
    (tree / "helper/helper.blood").write_text(f"namespace helper\n\n/// Returns the supplied time.\n{body}\n")
    (tree / "helper/package.blood").write_text('Package {\n    name: "helper"\n    caps: []\n}\n')
    (tree / "frame/frame_tests.blood").write_text(TEST)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BLOOD_")}
    env.update(BLOOD_TOOLCHAIN="local", BLOOD_TOOLCHAIN_AUTO="0", BLOOD_OFFLINE="1", BLOOD_CALLS="off",
               BLOOD_NO_VERDICT_CACHE="1", BLOOD_CC="clang-18", BLOOD_DB=str(tree / "store"),
               BLOOD_OBJ_CACHE=str(tree / "cache/objs"), XDG_CACHE_HOME=str(tree / "cache"),
               XDG_STATE_HOME=str(tree / "state"))
    (tree / "cache").mkdir(); (tree / "state").mkdir()
    def run(*command):
        p = subprocess.run(command, cwd=tree, env=env, text=True, capture_output=True, timeout=60)
        out = (p.stdout + p.stderr).replace(str(work), "$WORK").strip()
        print(f"$ {' '.join(map(str, command)).replace(str(BLOOD), 'blood')}\n{out[:900]}\n# exit {p.returncode}")
        return p.returncode, out
    print(f"== {name}\n{body}")
    result = [run(BLOOD, *c)[0] for c in (("check",), ("lint",), ("test", "--engine", "vm"),
              ("test", "--engine", "native"), ("build", "run.main", "--release", "-o", "case.bin"))]
    if not (tree / "case.bin").exists():
        return (*result, "not_built")
    states = []
    for _ in range(2):
        code, out = run("./case.bin")
        slot = re.search(r"slot=(\d+)", out)
        states.append("trap" if code else "right" if slot and int(slot[1]) == SLOT else "WRONG")
    return (*result, "/".join(states))

def main():
    version = subprocess.run([BLOOD, "--version"], text=True, capture_output=True).stdout.strip()
    print(version)
    with tempfile.TemporaryDirectory(prefix="blood-effect-") as temp:
        seen = {n: probe(n, b, Path(temp)) for n, b in CASES.items()}
    print("\ncase (check, lint, vm, native test, build, native state x2)")
    for n, r in seen.items():
        print(n, r)
    if "--require-safe" in sys.argv:
        leaks = [n for n, r in seen.items() if not n.startswith("valid") and r[0] == 0]
        print("accepted clocks:", leaks)
        return bool(leaks or seen["valid"] != EXPECTED["valid"])
    print("matches EXPECTED:", seen == EXPECTED)
    return seen != EXPECTED

sys.exit(main())
