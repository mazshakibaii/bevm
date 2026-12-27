#!/usr/bin/env python3
"""Print the summary of a finished verification as JSON. Only verify.sh calls this, after every check passed.

Usage: summary.py DIR COMMIT EXPECTED_FILE_OR_EMPTY SECONDS
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

LIMITS = "Results cover this commit and build host. Verification does not include an independent security review."


def main():
    out, commit, expected, seconds = Path(sys.argv[1]), *sys.argv[2:]

    def first(*command):
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.splitlines()[0]

    def digests(name):
        return {name: digest for digest, name in (x.split("  ", 1) for x in (out / name).read_text().splitlines())}

    def blood(name):
        return int(re.search(r" passed=(\d+) ", (out / "logs" / f"tests-{name}").read_text().splitlines()[-1])[1])

    toolchain = (out / "replay/toolchain.txt").read_text().splitlines()
    if toolchain[0] != commit:
        sys.exit("the replay is of another commit")
    steps = (out / "replay/steps.log").read_text().splitlines()
    whole = out / "replay/amsterdam/results.sha256"
    reused = re.search(r"\. Both corpora are reused from (\S+)$", steps[-1])
    if bool(reused) == whole.exists():
        sys.exit("the replay neither ran both corpora nor names the commit that did")
    llvm = Path(os.environ["BLOOD_LIBLLVM"])
    cargo = re.findall(r"^test result: ok\. (\d+) passed", (out / "logs/cargo.log").read_text(), re.M)
    print(json.dumps({
        "commit": commit,
        # Equal tree IDs mean equal files, so a later commit that only changes documents can be recognised.
        "trees": {path: first("git", "rev-parse", f"{commit}:{path}") for path in ("core", "adapters", "parity", "tests", "tools")},
        "binaries": digests("replay/binaries.sha256"),
        "expectedBinaries": "match" if expected else "not given",
        "results": digests("replay/results.sha256"),
        "amsterdam": digests("replay/amsterdam/results.sha256") if whole.exists() else {},
        "corporaReusedFrom": reused[1] if reused else None,
        "replay": steps[-1].split("] ", 1)[1],
        "bloodTests": {name: blood(name) for name in ("vm", "native", "release")},
        "cargoTests": sum(map(int, cargo)),
        "pythonTests": json.loads((out / "tests.json").read_text()),
        "toolchain": [*toolchain[1:], first("ld", "--version"), f"{llvm.name} {hashlib.sha256(llvm.read_bytes()).hexdigest()}"],
        "seconds": int(seconds),
        "limits": LIMITS,
    }, indent=1))


if __name__ == "__main__":
    main()
