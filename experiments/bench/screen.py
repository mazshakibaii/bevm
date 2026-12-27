"""Run the S05 screen on one pinned core. Usage: taskset -c CORE python3 -B screen.py BUILD_DIR NEW_OUT_DIR

BUILD_DIR comes from build.sh at the committed revision. In order: pilot and common count, 30 A/A pairs, 30 A/B pairs, a
wrong engine that must abort, the cost of the check alone, and the verdict. Every stage runs the unchanged kit runner,
and nothing is retried or discarded. Exits 0 only if the verdict passes. Do not run anything else on the machine.
"""
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

import verdict

ROOT = verdict.ROOT
WARMUP = 100_000
PILOT = 200_000
# The floor is 50 ms. run-01 used 80 ms and its A/A was noisy: the host's speed swings over about a second. The longer
# batch was set from evidence/S05/host-noise.log before run-02, which was declared in advance as the only repeat.
TARGET_NS = 240_000_000
CODE = ["core/bevm", "workspace.blood", "adapters", "experiments/bench", "parity"]


def text(*command):
    return subprocess.run([str(c) for c in command], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()


def ask(exe, name, count, *flags):
    case = next(c for c in verdict.kit.rows("tiny") if c["id"] == name)
    packet = json.dumps(verdict.kit.request(case, count, WARMUP)) + "\n"
    return json.loads(subprocess.run([str(exe), *flags], input=packet, text=True, capture_output=True, check=True).stdout)


def environment(cores):
    cpu = next(line.split(":")[1].strip() for line in open("/proc/cpuinfo") if line.startswith("model name"))
    governor = Path(f"/sys/devices/system/cpu/cpu{cores[0]}/cpufreq/scaling_governor")
    system = platform.freedesktop_os_release()["PRETTY_NAME"]
    fields = json.loads((ROOT / "parity/evidence/run.template.json").read_text())
    fields.update(
        cpu=f"{cpu}, {os.cpu_count()} vCPUs, {text('systemd-detect-virt')} guest",
        os=f"{system}, kernel {platform.release()}, glibc {platform.libc_ver()[1]}",
        affinity=f"vCPU {cores[0]} by taskset, runner and adapters. Host core and its sharing are unknown",
        governor=governor.read_text().strip() if governor.exists() else "not exposed to this guest",
        compilerFlags="Blood --release, x86-64-v3, overflow checks on. REVM opt-level 3, thin LTO, 16 codegen units, "
                      "panic=abort, target-cpu=x86-64-v3, overflow-checks=on",
        rustc=text("rustc", "--version"),
        bloodBuild=pinned_blood() + " release archive pinned by tools/blood/install.sh, libLLVM 20.1, " +
                   text("clang-18", "--version").splitlines()[0],
        allocator="glibc malloc in both",
        revmFeatures="revm-interpreter 43.0.2 [default,std]. Others in evidence/S05/build.log",
        bevmCommit=text("git", "log", "-1", "--format=%H", "--", "core/bevm"),
        adapterCommits=text("git", "log", "-1", "--format=%H", "--", "adapters"),
        buildLog="evidence/S05/build.log",
        reviewer="pending, host",
    )
    return fields


def pinned_blood():
    return re.search(r"^version=(\S+)$", (ROOT / "tools/blood/install.sh").read_text(), re.M)[1]


def machine(core):
    """Load average and the pinned core's tick counters, to spot steal and competing work."""
    names = "user nice system idle iowait irq softirq steal".split()
    ticks = next(line.split()[1:9] for line in open("/proc/stat") if line.startswith(f"cpu{core} "))
    return {"loadavg": open("/proc/loadavg").read().split()[:3], "ticks": dict(zip(names, map(int, ticks)))}


def wrong_result(path, code, count):
    """The costlier PUSH0 must exhaust exact-42's gas. A failed process proves nothing."""
    if code != 1 or (path / "summary.json").exists():
        return False
    try:
        row = json.loads((path / "raw.jsonl").read_text())
        result = row["A"]
        return (row["case"] == result["id"] == "exact-42" and "B" not in row
                and result["status"] == "exception" and result["gasLeft"] == 0 and result["output"] == "0x"
                and result["iterations"] == count and result["consistent"] is True and result["elapsedNs"] > 0)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    cores = sorted(os.sched_getaffinity(0))
    if len(cores) != 1:
        sys.exit("Pin one core with taskset")
    if text("git", "status", "--porcelain", "--", *CODE):
        sys.exit("Commit the code under test first")
    bevm, revm, wrong = (build / name for name in ("bevm-bench", "revm-bench", "bevm-wrong"))
    out.mkdir(parents=True)
    save = lambda name, value: (out / name).write_text(json.dumps(value, indent=2) + "\n")
    save("meta.json", environment(cores))
    before = machine(cores[0])

    pilot = [{"engine": exe.name, "case": name, "elapsedNs": ask(exe, name, PILOT)["elapsedNs"]}
             for _ in range(5) for name in verdict.kit.TINY for exe in (bevm, revm)]
    fastest = min(row["elapsedNs"] for row in pilot) / PILOT
    count = -(-int(TARGET_NS / fastest) // 100_000) * 100_000
    save("pilot.json", {"iterations": PILOT, "warmup": WARMUP, "fastestNsPerFrame": fastest, "chosenIterations": count,
                        "samples": pilot})

    def kit(name, *engines):
        command = ["parity/tools/bench.py", *engines, "--meta", out / "meta.json", "--iterations", count, "--warmup",
                   WARMUP, "--pairs", 2 if name == "wrong" else 30, "--out", out / name]
        done = subprocess.run([sys.executable, "-B", *map(str, command)], cwd=ROOT, text=True, capture_output=True)
        shown = " ".join(map(str, command)).replace(str(build), "BUILD").replace(str(out), "OUT")
        log.append(f"$ python3 -B {shown}\n{(done.stdout + done.stderr).replace(str(build), 'BUILD').strip()}\nexit {done.returncode}\n")
        (out / "commands.log").write_text("\n".join(log))
        return done.returncode

    out = out.resolve()
    log = []
    kit("aa", "--aa", "--revm", revm)
    kit("ab", "--bevm", bevm, "--revm", revm)
    aborted = wrong_result(out / "wrong", kit("wrong", "--bevm", wrong, "--revm", revm), count)
    control = []
    for _ in range(5):
        for name in verdict.kit.TINY:
            for exe in (bevm, revm):
                row = ask(exe, name, 20 * count, "--control")
                control.append({"engine": exe.name, "case": name, "nsPerCheck": round(row["elapsedNs"] / 20 / count, 3)})
    save("check-cost.json", {"iterations": 20 * count, "samples": control})
    save("machine.json", {"before": before, "after": machine(cores[0])})
    result = verdict.classify(out / "aa", out / "ab")
    if not aborted:
        result["reasons"].append("the wrong engine was not refused")
        for case in result["cases"].values():
            case["verdict"] = "inconclusive"
            case.pop("overhead", None)
    save("verdict.json", result)
    print(json.dumps(result, indent=2))
    return int(bool(result["reasons"]))


if __name__ == "__main__":
    sys.exit(main())
