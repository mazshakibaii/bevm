"""Run the full kit smoke command on both executables and require exactly the recorded S03 outcome.

Usage: smoke.py BEVM REVM LOG_DIR
REVM must pass 235/235. BEVM must pass 156/235 and report each frame in GAPS as unsupported. The gaps still fail the
kit's own command. A closed gap also fails here, so the list and the report have to be updated together.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOTAL = 235
GAPS = {f"{kind}-{n}" for kind in ("dup", "swap", "dup-underflow", "swap-underflow") for n in range(1, 17)} | {
    "add", "subtract-order", "div-zero", "add-wrap", "add-underflow", "pop-underflow", "early-jump", "jump-into-push",
    "valid-jump", "untaken-jump", "mem-byte", "zero-memory", "msize-rounding", "program-counter", "remaining-gas",
}


def run(log, *command):
    """Combined output is printed by the caller and kept whole in `log`."""
    done = subprocess.run([sys.executable, "-B", *map(str, command)], text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)
    log.write_text(done.stdout, encoding="utf8")
    return done.returncode, done.stdout.splitlines()


def kit(engine, path, gaps, logs):
    code, lines = run(logs / f"smoke-{engine}.log", ROOT / "parity/tools/parity.py", "smoke", "--", path)
    failed = [line for line in lines if line.startswith("FAIL ")]
    print(f"## Full kit smoke, {engine}")
    print(*[line for line in lines if line not in failed], f"exit {code}", sep="\n")
    unsupported = {line.split()[1] for line in failed if line.endswith(" got unsupported")}
    problems = [line for line in failed if not line.endswith(" got unsupported")]
    problems += [f"{name} is a new gap" for name in sorted(unsupported - gaps)]
    problems += [f"{name} is no longer a gap" for name in sorted(gaps - unsupported)]
    if f"Smoke: {TOTAL - len(gaps)}/{TOTAL} passed. Missing 0." not in lines or code != bool(gaps):
        problems.append(f"expected {TOTAL - len(gaps)}/{TOTAL}, none missing and exit {int(bool(gaps))}")
    return [f"{engine}: {problem}" for problem in problems]


def main():
    if len(sys.argv) != 4:
        sys.exit("Usage: smoke.py BEVM REVM LOG_DIR")
    bevm, revm, logs = map(Path, sys.argv[1:])
    problems = kit("bevm", bevm, GAPS, logs) + kit("revm", revm, set(), logs)
    code, lines = run(logs / "smoke-steps.log", ROOT / "adapters/compare.py", bevm, revm,
                      ROOT / "parity/data/smoke.jsonl", "--quiet")
    print("## Smoke inputs, step by step", *lines, f"exit {code}", sep="\n")
    want = f"{TOTAL} frames. {TOTAL - len(GAPS)} agrees, {len(GAPS)} unsupported by bevm"
    if code != 3 or want not in lines:
        problems.append(f"steps: expected '{want}' and exit 3")
    if problems:
        print("UNEXPECTED", *problems, sep="\n  ")
        return 1
    print(f"As recorded. {len(GAPS)} known gaps still fail the full smoke, so BEVM does not claim parity.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
