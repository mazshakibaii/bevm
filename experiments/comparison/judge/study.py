#!/usr/bin/env python3
"""Build and judge ab ar bb br from HEAD: study.py OUT.json [--samples 3] [--cpus 0-5].

Each sample uses a fresh export of HEAD and empty Blood and Cargo caches. It times one clean build
and one repeat with nothing changed. The OS page cache and installed toolchains stay warm, and an
empty Blood store also rebuilds Blood's standard library, which Rust ships compiled. Tools and settings
come from the caller's environment, for example the env file from tools/evm/prepare.sh. ab's build.sh
makes its own empty store on every call, so its repeat build is not a no-op.
"""
import argparse, hashlib, json, os, pathlib, platform, re, shutil, subprocess, sys, tempfile, time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TOOLS = ("blood", "rustc", "cargo", "clang-18", "ld", "strip", "readelf", "taskset", "git", "tar")
ENTRIES = ["ab", "ar", "bb", "br"]  # task, then b for Blood or r for Rust


def output(*command, **options):
    return subprocess.run(command, check=True, capture_output=True, text=True, **options).stdout.strip()


def digest(path):
    return hashlib.sha256(pathlib.Path(path).resolve().read_bytes()).hexdigest()


def judge(entry, binary):
    done = subprocess.run([sys.executable, "-B", str(HERE / "check.py"), entry[0], str(binary)],
                          capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr).strip()


def build(entry, tree, binary, env, cpus):
    command = ["taskset", "-c", cpus, "./build.sh", str(binary)]
    start = time.perf_counter()
    done = subprocess.run(command, cwd=tree / "experiments/comparison" / entry, env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    seconds = time.perf_counter() - start
    if done.returncode or not binary.is_file():
        raise RuntimeError(f"build exit {done.returncode}: {done.stdout[-2000:]}")
    return round(seconds, 3)


def sample(entry, base, cpus):
    with tempfile.TemporaryDirectory(prefix=f"study-{entry}-") as d:
        d = pathlib.Path(d)
        tree, cache, binary = d / "tree", d / "cache", d / "out" / entry
        for path in (tree, cache, binary.parent):
            path.mkdir()
        archive = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(tree)], input=archive, check=True)
        env = {**base, "PWD": str(tree), "BLOOD_DB": f"{cache}/store", "BLOOD_OBJ_CACHE": f"{cache}/objs",
               "XDG_CACHE_HOME": f"{cache}/xdg", "XDG_STATE_HOME": f"{cache}/state",
               "CARGO_TARGET_DIR": f"{cache}/cargo"}
        row = {"entry": entry, "clean_s": build(entry, tree, binary, env, cpus)}
        first = binary.read_bytes()
        row["unchanged_s"] = build(entry, tree, binary, env, cpus)
        row["unchanged_same_binary"] = binary.read_bytes() == first
        stripped = d / "stripped"
        output("strip", "-o", str(stripped), str(binary))
        row |= {"bytes": len(first), "stripped_bytes": stripped.stat().st_size,
                "sha256": hashlib.sha256(first).hexdigest()}
        row["judge_exit"], row["judge"] = judge(entry, binary)
        row["stripped_judge_exit"], stripped_text = judge(entry, stripped)
        row["stripped_same_verdict"] = stripped_text == row["judge"]
        row["needs"] = re.findall(r"NEEDED.*\[(.*)\]", output("readelf", "-dW", str(binary)))
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--cpus", default="0-5")
    parser.add_argument("--entries", nargs="+", default=ENTRIES)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be at least 1")
    if args.out.exists():
        parser.error(f"{args.out} already exists")

    missing = [name for name in TOOLS if not shutil.which(name)]
    if missing:
        parser.error(f"not on PATH: {' '.join(missing)}")

    env = dict(os.environ)
    rustc = pathlib.Path(output("rustc", "--print", "sysroot"), "bin/rustc")
    report = {"commit": output("git", "rev-parse", "HEAD", cwd=ROOT), "host": platform.platform(),
              "cpus": args.cpus, "load_at_start": os.getloadavg(),
              "versions": {name: output(name, "--version", env=env) for name in ("blood", "rustc", "clang-18", "ld")},
              "tool_sha256": {"blood": digest(shutil.which("blood")), "rustc": digest(rustc),
                              "clang-18": digest(shutil.which("clang-18"))},
              "samples": []}
    for number in range(args.samples):
        turn = number % len(args.entries)  # start each round on a different entry
        for entry in args.entries[turn:] + args.entries[:turn]:
            try:
                row = sample(entry, env, args.cpus)
            except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
                row = {"entry": entry, "error": str(error)}
            report["samples"].append({"round": number + 1, **row})
            print(json.dumps(report["samples"][-1]), flush=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    return int(any(row.get("judge_exit") != 0 or row.get("stripped_judge_exit") != 0 for row in report["samples"]))


if __name__ == "__main__":
    sys.exit(main())
