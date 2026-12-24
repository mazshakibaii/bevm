#!/usr/bin/env python3
"""List the crates behind native-precompile on x86-64 Linux: declared licence, use and the notice files each one ships.

Usage: crates.py [--check]. --check compares the list with third_party/native-precompile.tsv. Works offline from Cargo's
cache. The list is an inventory for the owner's licence decision. It is not legal advice.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SAVED = ROOT / "third_party/native-precompile.tsv"
PINNED = ["--locked", "--offline", "--manifest-path", ROOT / "adapters/precompile/Cargo.toml"]
TARGET = "x86_64-unknown-linux-gnu"
NOTICE = re.compile(r"(licen[cs]e|copying|notice|unlicense|copyright)", re.I)


def cargo(*args):
    return subprocess.run(["cargo", *args, *PINNED], check=True, capture_output=True, text=True).stdout


def tree(edges):
    """(name, version) of every crate that Cargo builds along these edges, without the program itself."""
    rows = cargo("tree", "--target", TARGET, "--prefix", "none", "--format", "{p}", "-e", edges).splitlines()
    found = {tuple(re.match(r"(\S+) v(\S+)", row).groups()) for row in rows}
    return found - {("native-precompile", "0.0.0")}


def listing():
    packages = {(p["name"], p["version"]): p for p in json.loads(cargo("metadata", "--format-version", "1", "--filter-platform", TARGET))["packages"]}
    linked = tree("normal,no-proc-macro")
    out = ["crate\tversion\tdeclared licence\tuse\tnotice files in the crate"]
    for key in sorted(tree("normal,build")):
        package = packages[key]
        files = sorted(f.name for f in Path(package["manifest_path"]).parent.iterdir() if NOTICE.search(f.name))
        out.append("\t".join([*key, package["license"] or "none declared", "linked" if key in linked else "build only", ", ".join(files) or "none"]))
    return "\n".join(out) + "\n"


def main():
    now = listing()
    if sys.argv[1:] == ["--check"]:
        if now != SAVED.read_text():
            sys.exit(f"{SAVED.relative_to(ROOT)} does not list the locked crates. Write it again with crates.py and review the changes")
        print(f"{len(now.splitlines()) - 1} crates match {SAVED.relative_to(ROOT)}")
    else:
        sys.stdout.write(now)


if __name__ == "__main__":
    main()
