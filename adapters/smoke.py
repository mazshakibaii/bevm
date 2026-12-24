"""Run the full kit smoke command on both executables, then compare them step by step.

Usage: smoke.py BEVM REVM LOG_DIR
Both must pass 235/235 and agree at every step. An unsupported frame is a failure here like any other.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOTAL = 235


def run(log, *command):
    """Combined output is printed by the caller and kept whole in `log`."""
    done = subprocess.run([sys.executable, "-B", *map(str, command)], text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT)
    log.write_text(done.stdout, encoding="utf8")
    return done.returncode, done.stdout.splitlines()


def kit(engine, path, logs):
    code, lines = run(logs / f"smoke-{engine}.log", ROOT / "parity/tools/parity.py", "smoke", "--", path)
    print(f"## Full kit smoke, {engine}", *lines, f"exit {code}", sep="\n")
    if code or f"Smoke: {TOTAL}/{TOTAL} passed. Missing 0." not in lines:
        return [f"{engine}: expected {TOTAL}/{TOTAL}, none missing and exit 0"]
    return []


def main():
    if len(sys.argv) != 4:
        sys.exit("Usage: smoke.py BEVM REVM LOG_DIR")
    bevm, revm, logs = map(Path, sys.argv[1:])
    problems = kit("bevm", bevm, logs) + kit("revm", revm, logs)
    code, lines = run(logs / "smoke-steps.log", ROOT / "adapters/compare.py", bevm, revm,
                      ROOT / "parity/data/smoke.jsonl", "--quiet")
    print("## Smoke inputs, step by step", *lines, f"exit {code}", sep="\n")
    want = f"{TOTAL} frames. {TOTAL} agrees"
    if code or want not in lines:
        problems.append(f"steps: expected '{want}' and exit 0")
    if problems:
        print("UNEXPECTED", *problems, sep="\n  ")
        return 1
    print("As recorded. The smoke covers frames without a host and does not establish parity.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
