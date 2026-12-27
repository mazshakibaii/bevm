#!/usr/bin/env python3
"""Pack one clean commit and its own whole verification into a private candidate directory. See docs/release.md.

python3 -I -B tools/release/package.py build --verified DIR --prepared DIR --out NEW_DIR
python3 -I -B tools/release/package.py verify DIR --seal SHA256

Works offline, runs none of the packed binaries and publishes nothing. Exit 0 only if every check holds.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
STATUS = "EXPERIMENTAL"
LEGACY_STATUS = "UNAPPROVED RESEARCH PREVIEW"  # Earlier sealed packages.
BLOOD = ("bevm-frame", "bevm-tx", "eth-trie", "eth-tx")
BINARIES = tuple(sorted((*BLOOD, "native-precompile")))
RESULTS = ("full.jsonl", "full.json", "bridge.jsonl", "transactions.jsonl", "sample.jsonl")
CONTROLS = {"wrong-gas.jsonl": "gas-used", "wrong-reason.jsonl": "wrong-exception"}
TEXTS = ("toolchain.txt", "steps.log", "binaries.sha256", "results.sha256")
DONE = "all checks hold: 14664 corpus, 94 transactions, 20 sample, 2 controls, 235 frames"
TOOLCHAIN = (r"blood 0\.0\.24 \(store vintage #e480e909\)", r".*clang version 18\..*", r"rustc 1\.97\.1 .*", r"Python 3\..*",
             r"Linux \S+ x86_64")
ENGINES = {"vm", "native", "release"}  # Where the Blood tests run.
POLICY = "tools/release/tests.json"
RECORD = "evidence/release-readiness/engine.sha256"  # The Blood binaries that the release notes describe.
LIMIT = 64 << 20  # Bytes per input file. The largest real one is under 3 MB.
README = f"""BEVM for Ethereum Osaka and Amsterdam ({STATUS})

Use synthetic data. This build has not had an independent security review.
Keep this local package private. See docs/dependencies.md in source.tar for
the outstanding third-party notices and MANIFEST.json for build details.

Get the seal separately from the sender and substitute it for SEAL below.
  echo "SEAL  SHA256SUMS" | sha256sum --check --strict && sha256sum --check --strict --quiet SHA256SUMS
See docs/release.md in source.tar for the full check.
"""


class Refused(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Refused(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    """Bytes of a regular file. Links, devices and oversized files are refused."""
    try:
        with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
            info = os.fstat(f.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_size <= LIMIT, f"{path} is not a regular file of allowed size")
            return f.read(LIMIT + 1)
    except OSError as error:
        raise Refused(f"cannot read {path}: {error.strerror}") from None


def put(path, data, mode=0o600):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(data)
    path.chmod(mode)


def git(*args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_NO_REPLACE_OBJECTS": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
    done = subprocess.run(["git", "-C", ROOT, *args], env=env, capture_output=True)
    need(done.returncode == 0, f"git {args[0]}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def source(work):
    """Commit, commit time and tar of a clean checkout. Unpacks the committed files under `work`."""
    commit = git("rev-parse", "HEAD").decode().strip()
    need(not git("status", "--porcelain", "--untracked-files=all"), "the checkout is not clean")
    need(all(x.startswith("H ") for x in git("ls-files", "-v").decode().splitlines()), "the index has hidden or skipped files")
    tree = git("ls-tree", "-rz", commit).decode().split("\0")[:-1]
    need(all(x.startswith("100") for x in tree), "the commit has links or submodules")
    data = git("-c", "tar.umask=0022", "archive", "--format=tar", "--prefix=bevm/", commit)
    put(work / "source.tar", data)
    with tarfile.open(work / "source.tar") as tar:
        members = [m for m in tar if not m.isdir()]
        need({m.name for m in members} == {"bevm/" + x.split("\t", 1)[1] for x in tree}, "the archive leaves out tracked files")
        tar.extractall(work, filter="data")
    return commit, git("show", "-s", "--format=%cI", commit).decode().strip(), data


def digests(data):
    """{name: digest} of a sha256sum list. Lines that start with # are notes."""
    rows = [re.fullmatch(r"([0-9a-f]{64})  (\S.*)", x) for x in data.decode().splitlines() if not x.startswith("#")]
    need(all(rows) and len({r[2] for r in rows}) == len(rows), "malformed or repeated digest line")
    return {r[2]: r[1] for r in rows}


def replay(run, prepared, commit, work):
    """The files of a whole replay of `commit`, read once. Every later check uses these bytes."""
    need(run.is_dir() and sorted(os.listdir(run / "bin")) == list(BINARIES), f"bin must hold exactly {', '.join(BINARIES)}")
    files = {n: read(run / n) for n in (*RESULTS, *CONTROLS, *TEXTS)}
    bins = {n: read(run / "bin" / n) for n in BINARIES}

    lines = files["toolchain.txt"].decode().splitlines()
    need(lines[:1] == [commit], "the replay is of another commit than this checkout")
    need(len(lines) == 6 and all(map(re.fullmatch, TOOLCHAIN, lines[1:])), "toolchain.txt differs from the pinned versions")
    need(files["steps.log"].decode().rstrip("\n").split("\n")[-1].endswith("] " + DONE), "steps.log does not end with a whole pass")

    listed = digests(files["binaries.sha256"])
    need(listed.pop("revm-frame (prebuilt)", None) and listed == {n: sha(b) for n, b in bins.items()}, "a binary digest differs")
    need(digests(files["results.sha256"]) == {n: sha(files[n]) for n in RESULTS}, "a result digest differs")
    for name, data in bins.items():
        need(data[:7] == b"\x7fELF\x02\x01\x01" and data[18:20] == b"\x3e\x00", f"{name} is not an x86-64 ELF file")

    # The committed strict check, on private copies and against the committed corpus digest.
    saved = work / "check"
    for name in RESULTS:
        put(saved / name, files[name])
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(work), "S": str(prepared), "BASE": ""}
    done = subprocess.run(["bash", work / "bevm/evidence/sprint/replay.sh", "--check", saved], env=env, capture_output=True)
    need(done.returncode == 0, f"the strict replay check failed:\n{done.stderr.decode(errors='replace')[-2000:]}")
    need(files["transactions.jsonl"] == read(work / "bevm/evidence/transactions/results.jsonl"), "transactions differ from the committed 94")
    sample = [json.loads(x) for x in files["sample.jsonl"].splitlines()]
    ids = [r["caseId"] for r in sample]
    need(len(set(ids)) == len(ids) == 20 and all(r["status"] == "pass" for r in sample), "the sample is not 20 passes")
    for name, why in CONTROLS.items():
        rows = [json.loads(x) for x in files[name].splitlines()]
        failed = [(r["status"], r.get("class")) for r in rows if r["status"] != "pass"]
        need([r["caseId"] for r in rows] == ids and failed == [("fail", why)], f"{name} did not fail its one case")
    return files, bins, lines


def verification(path, commit, files, bins, work):
    """The summary of tools/release/verify.sh. It exists only after every test ran, so a replay alone cannot be packed."""
    data = read(path)
    m = json.loads(data)
    need(m["commit"] == commit, "the verification summary is of another commit")
    need(m["binaries"] == digests(files["binaries.sha256"]) and m["results"] == digests(files["results.sha256"]),
         "the verification summary is of another replay")

    def ran(count):
        return type(count) is int and count > 0
    blood, python = m["bloodTests"], m["pythonTests"]
    need(set(blood) == ENGINES and len(set(blood.values())) == 1 and all(map(ran, blood.values())),
         f"the Blood tests did not all run on exactly {', '.join(sorted(ENGINES))}")
    need(ran(m["cargoTests"]), "no Cargo tests ran")
    # The packed policy says which classes must have run. An empty or shorter list in the summary is no pass.
    policy = json.loads(read(work / "bevm" / POLICY))
    need(policy["required"] and set(python["required"]) == set(policy["required"]) and all(map(ran, python["required"].values())),
         "the required Python classes are not exactly those of the packed policy, or one did not run")
    need(python["found"] == python["passed"] + len(python["notRun"])
         and all(any(t == n or t.startswith(n + ".") for n in policy["optional"]) for t in python["notRun"]),
         "the Python totals leave out a test, or one was skipped without permission")
    need(digests(read(work / "bevm" / RECORD)) == {n: sha(bins[n]) for n in BLOOD},
         f"{RECORD} and so the release notes describe other binaries")
    return data


def manifest(commit, when, tar, files, bins, lines):
    lock = read(ROOT / "adapters/precompile/Cargo.lock")
    return {
        "name": "bevm-osaka-preview", "status": STATUS, "distribution": "private, restricted",
        "target": "Linux x86-64-v3, glibc",
        "scope": "Osaka and Amsterdam transaction execution. 14,664 and 16,907 state_test and 94 transaction_test cases on one host. "
                 "Excludes block validation, networking, other forks and arm64.",
        "source": {"commit": commit, "committed": when, "file": "source.tar", "sha256": sha(tar)},
        "versions": dict(zip(("blood", "clang", "rustc", "python", "host"), lines[1:])),
        "references": {"EELS": "tests@v21.0.3", "REVM": "6b2e655b91f21c3a21770bed78def5b379ed1d17",
                       "precompileCargoLockSha256": sha(lock)},
        "prerequisites": ["an x86-64-v3 CPU", "glibc 2.34 or newer, run only with 2.39 on Ubuntu 24.04", "libgcc_s.so.1 for native-precompile",
                          "Python 3.11+ for the adapters", "docs/evm-replay.md in source.tar for a replay"],
        "binaries": {n: {"bytes": len(b), "sha256": sha(b), "language": "Blood" if n in BLOOD else "Rust"} for n, b in bins.items()},
        "provenance": {"madeBy": "tools/release/verify.sh in source.tar", "tests": "verification.json",
                       "checkedAgain": "full corpus rows, transactions, sample, controls",
                       "notCheckedAgain": "The build itself. A replay directory is only as trustworthy as the machine that wrote it.",
                       "results": {n: sha(files[n]) for n in RESULTS}},
        "licences": "Not cleared for external redistribution. See docs/dependencies.md in source.tar.",
    }


def build(args):
    verified, prepared, out = args.verified.resolve(), args.prepared.resolve(), Path(os.path.abspath(args.out))
    need(not os.path.lexists(out), f"{out} exists")
    need(out.parent.is_dir(), f"{out.parent} is not a directory")
    need(not out.parent.resolve().is_relative_to(ROOT), "the candidate must be outside the checkout")
    os.umask(0o077)
    work = Path(tempfile.mkdtemp(prefix=f".{out.name}.", dir=out.parent))
    try:
        commit, when, tar = source(work)
        files, bins, lines = replay(verified / "replay", prepared, commit, work)
        summary = verification(verified / "summary.json", commit, files, bins, work)
        stage = work / "candidate"
        packed = {"source.tar": tar, "README.txt": README.encode(), "verification.json": summary}
        packed |= {f"bin/{n}": b for n, b in bins.items()} | {f"replay/{n}": b for n, b in files.items()}
        packed["MANIFEST.json"] = (json.dumps(manifest(commit, when, tar, files, bins, lines), indent=1) + "\n").encode()
        for name, data in packed.items():
            put(stage / name, data, 0o700 if name.startswith("bin/") else 0o600)
        sums = "".join(f"{sha(data)}  {name}\n" for name, data in sorted(packed.items())).encode()
        put(stage / "SHA256SUMS", sums)
        verify(stage, sha(sums))
        need(git("rev-parse", "HEAD").decode().strip() == commit and not git("status", "--porcelain", "--untracked-files=all"),
             "the checkout changed while packing")
        need(not os.path.lexists(out), f"{out} exists")
        stage.rename(out)
    finally:
        shutil.rmtree(work)
    print(f"{STATUS}, private\n{out}\ncommit {commit}\nSEAL {sha(sums)}")


def verify(candidate, seal):
    sums = read(candidate / "SHA256SUMS")
    need(sha(sums) == seal, "SHA256SUMS does not match the seal")
    listed = digests(sums)
    found = set()
    for folder, dirs, names in os.walk(candidate):
        for name in (*dirs, *names):
            path = Path(folder, name)
            if path.is_symlink() or name in names:
                found.add(str(path.relative_to(candidate)))
    found.discard("SHA256SUMS")
    need(found == set(listed), f"missing or unlisted files: {', '.join(sorted(found ^ set(listed)))}")
    for name, digest in listed.items():
        need(sha(read(candidate / name)) == digest, f"{name} differs from its digest")
    m = json.loads(read(candidate / "MANIFEST.json"))
    need(m["status"] in (STATUS, LEGACY_STATUS), "unknown package status")
    need(m["source"]["sha256"] == listed["source.tar"], "the manifest does not describe this source")
    need({f"bin/{n}": b["sha256"] for n, b in m["binaries"].items()} == {n: d for n, d in listed.items() if n.startswith("bin/")},
         "the manifest does not describe these binaries")
    with tarfile.open(candidate / "source.tar") as tar:
        need(tar.pax_headers.get("comment") == m["source"]["commit"], "source.tar is of another commit")
    need(read(candidate / "replay/toolchain.txt").decode().split("\n")[0] == m["source"]["commit"], "the replay is of another commit")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build")
    b.add_argument("--verified", type=Path, required=True, help="output directory of tools/release/verify.sh")
    b.add_argument("--prepared", type=Path, required=True, help="S, which holds corpus29/manifest.jsonl")
    b.add_argument("--out", type=Path, required=True, help="new directory outside the checkout")
    v = commands.add_parser("verify")
    v.add_argument("candidate", type=Path)
    v.add_argument("--seal", required=True, help="SHA-256 of SHA256SUMS, received separately")
    args = parser.parse_args()
    try:
        if args.command == "build":
            build(args)
        else:
            verify(args.candidate, args.seal)
            print("Every file matches the seal.")
    except (Refused, OSError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError) as error:
        print(f"REFUSED {error if isinstance(error, Refused) else repr(error)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
