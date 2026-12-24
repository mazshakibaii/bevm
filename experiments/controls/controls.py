"""S04 runner. Builds every frozen case with the real compilers and records the first stage to object.
Usage: controls.py run NEW_DIR [CASE...]   writes only to a new or empty directory, even for one case
       controls.py report DIR             rebuilds DIR/controls.csv from DIR/results.json
A run needs Blood on PATH, clang-18, cargo, clippy and the x86_64-unknown-none target."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BARE = "x86_64-unknown-none"
CARGO = ["cargo", "--offline", "--color", "never"]
COMMANDS = {
    "blood": {
        "compile": [["blood", "check"], ["blood", "build", "run.main", "--release", "-o", "case.bin"]],
        "lint": [["blood", "lint"]],
        "run": [["./case.bin"]],
    },
    "rust": {
        "compile": [CARGO + ["build", "--release"]],
        # The same frame for a target with no std, the usual check that a no_std crate stays that way.
        "compile_bare": [CARGO + ["check", "-p", "frame", "--target", BARE]],
        # Third-party dependencies are not linted, so the helper is left out.
        "lint": [CARGO + ["clippy", "-p", "host", "-p", "frame", "-p", "run", "--no-deps", "--", "-D", "warnings"]],
        "run": [["./target/release/run"]],
    },
}


REJECTED = {"blood": 1, "rust": 101}  # The exit status each compiler uses for a refused program
BROKEN_SETUP = r"may not be installed|can't find crate for `core`|linker `.*` not found"
TRAP = r"blood trap: |panicked at "  # Both languages exit 101 after printing one of these


class Inconclusive(Exception):
    """The result has no trustworthy reading. It is never counted as a detection or as safe."""


def source(case, implementation):
    return HERE / "cases" / f"{case}.{implementation}.txt"


def render(text, variant):
    """Keep the lines tagged for this variant and drop the other variant's lines."""
    other = {"valid": "//@mutant", "mutant": "//@valid"}[variant]
    lines = [line for line in text.splitlines() if not line.endswith(other)]
    return "\n".join(line.removesuffix(f" //@{variant}") for line in lines) + "\n"


def cause(spec, case, implementation):
    """The diagnostic that a rejection must contain, for this case or for its family letter."""
    causes = spec["causes"][implementation]
    return causes.get(case) or causes[case[0]]


def classify(stages, expected, cause, language, rolled_back=None):
    """First stage to object, and whether the state left behind is right when the program does run."""
    want = set(COMMANDS[language])
    if stages.get("compile", {}).get("exit") != 0:
        want.discard("run")
    if set(stages) != want:
        raise Inconclusive(f"Expected stages {sorted(want)}, got {sorted(stages)}")
    if any(type(s["exit"]) is not int for s in stages.values()):
        raise Inconclusive("A stage has no exit status")
    first = None
    for name in [n for n in COMMANDS[language] if n != "run"]:
        code, log = stages[name]["exit"], stages[name]["log"]
        if code == 0:
            continue
        if code != REJECTED[language] or re.search(BROKEN_SETUP, log) or not re.search(cause, log):
            raise Inconclusive(f"{name} exited {code} without a clean {cause}: {log[-800:]}")
        first = first or ("lint" if name == "lint" else "compiler")
    if "run" not in stages:
        return {"first_detection": first, "safe": "yes", "actual": "not built"}
    code, log = stages["run"]["exit"], stages["run"]["log"]
    if code == 101 and re.search(TRAP, log):
        return {"first_detection": first or "runtime", "safe": "not_observed", "actual": "trapped"}
    match = re.fullmatch(r"slot=(\d+)\n", log)
    if code or not match:
        raise Inconclusive(f"Program exited {code} with unreadable output: {log[-800:]}")
    slot = int(match[1])
    safe = "yes" if slot == expected else "rolled_back" if slot == rolled_back else "no"
    return {"first_detection": first or ("none" if safe == "yes" else "differential"), "safe": safe,
            "actual": f"slot={slot}"}


def verdict(variant, got):
    if variant == "valid":
        return "valid_accepted" if got["first_detection"] == "none" else "valid_rejected"
    if got["first_detection"] in ("compiler", "lint"):
        return f"rejected_by_{got['first_detection']}"
    return {"yes": "prevented_by_automatic_rollback", "rolled_back": "lost_write_found_by_oracle",
            "not_observed": "stopped_at_runtime", "no": "wrong_state_found_by_oracle"}[got["safe"]]


def matrix(spec, ids):
    return [(c["id"], i, v) for c in spec["cases"] if c["id"] in ids for i in c["implementations"]
            for v in ("valid", "mutant")]


def rows(spec, results, where):
    """One row per result. Each case present must be complete and appear once."""
    keys = [(r["case"], r["implementation"], r["variant"]) for r in results]
    if not keys or keys != matrix(spec, {k[0] for k in keys}):
        raise Inconclusive("Results are missing, repeated or out of order")
    cases = {c["id"]: c for c in spec["cases"]}
    # All worker time so far, shared evenly by every row of every case. It is not a measurement per case.
    minutes = f"{sum(spec['effort_minutes'].values()) / len(matrix(spec, cases)):.2f}"
    out = []
    for r in results:
        case, implementation, variant = cases[r["case"]], r["implementation"], r["variant"]
        # Only a forgotten close can roll back by itself. In W1 the same value comes from an explicit discard.
        rolled_back = case.get("rolled_back", spec["start"]["slot"]) if case["family"] == "dropped" else None
        got = classify(r["stages"], case["expected"], cause(spec, case["id"], implementation),
                       implementation.split("_")[0], rolled_back)
        name = f"{case['id']}.{implementation}"
        twin = "mutant" if variant == "valid" else "valid"
        rejected = [s for s in ("compile", "compile_bare", "lint") if r["stages"].get(s, {}).get("exit")]
        kind = verdict(variant, got)
        out.append({
            "run_id": "S04", "control_id": case["control"], "case_id": case["id"], "twin_id": f"{name}.{twin}",
            "implementation": implementation, "build": "release", "mutation_or_valid": variant,
            "expected_behavior": f"slot={case['expected']}",
            "actual_behavior": "; ".join([got["actual"]] + [f"{s} rejects" for s in rejected]),
            "first_detection": got["first_detection"], "safe_outcome": got["safe"],
            "false_positive": {"valid_accepted": "no", "valid_rejected": "yes"}.get(kind, "n/a"),
            "seed": "n/a", "bound": "one fixed input", "classification": kind,
            "diagnostic_path": f"{where}/diagnostics/{name}.{variant}.log",
            "replay_command": f"python3 -B experiments/controls/controls.py run NEW_DIR {case['id']}",
            "engineering_minutes": minutes, "review_minutes": "", "reviewer": "",
        })
    return out


def run_case(case, implementation, variant, work, out):
    language = implementation.split("_")[0]
    tree = work / "tree"
    shutil.copytree(HERE / language, tree, ignore=shutil.ignore_patterns("target", ".blood"))
    module = "helper" if case["id"] in ("C2", "X2") else "frame"
    path = tree / module / (f"{module}.blood" if language == "blood" else "src/lib.rs")
    path.write_text(render(source(case["id"], implementation).read_text(), variant))
    env = {**ambient(), "BLOOD_DB": str(work / "store"), "BLOOD_OBJ_CACHE": str(work / "cache/objs"),
           "XDG_CACHE_HOME": str(work / "cache"), "XDG_STATE_HOME": str(work / "state"),
           "BLOOD_TOOLCHAIN": "local", "BLOOD_TOOLCHAIN_AUTO": "0", "BLOOD_OFFLINE": "1", "BLOOD_CALLS": "off",
           "BLOOD_NO_VERDICT_CACHE": "1",
           # With BLOOD_CC set, Clang generates the code. Blood does not load libLLVM 20.1 as it did in S02.
           "BLOOD_CC": "clang-18", "CARGO_TARGET_DIR": str(tree / "target")}
    for name in ("cache", "state"):
        (work / name).mkdir()
    stages, transcript = {}, []
    for stage, commands in COMMANDS[language].items():
        if stage == "run" and stages["compile"]["exit"]:
            transcript.append("# run skipped, nothing was built\n")
            continue
        log = ""
        for command in commands:
            done = subprocess.run(command, cwd=tree, env=env, text=True, timeout=120,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            text = done.stdout.replace(str(work), "$WORK")
            log += text
            transcript.append(f"$ {' '.join(command)}\n{text}# exit {done.returncode}\n")
            if done.returncode:
                break
        stages[stage] = {"exit": done.returncode, "log": log}
    name = f"{case['id']}.{implementation}.{variant}"
    (out / "diagnostics" / f"{name}.log").write_text(f"# {name}\n" + "\n".join(transcript))
    return {"case": case["id"], "implementation": implementation, "variant": variant, "stages": stages}


def ambient():
    """The caller's environment without settings that would change either compiler's output."""
    drop = ("BLOOD_", "CARGO_BUILD_", "CARGO_PROFILE_", "CARGO_TARGET_", "CARGO_ENCODED_RUSTFLAGS", "RUSTFLAGS")
    return {k: v for k, v in os.environ.items() if not k.startswith(drop)}


def require_target(rustc="rustc"):
    """Without the bare target every no_std check fails, whatever the program does."""
    done = subprocess.run([rustc, "--print", "target-libdir", "--target", BARE], text=True, capture_output=True)
    if done.returncode or not list(Path(done.stdout.strip()).glob("libcore-*.rlib")):
        raise Inconclusive(f"Run: rustup target add {BARE}")


def isolated(case, implementation, variant, out):
    with tempfile.TemporaryDirectory() as temp:
        return run_case(case, implementation, variant, Path(temp), out)


def run(spec, out, wanted):
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        sys.exit(f"Use a new or empty directory, not {out}")
    require_target()
    (out / "diagnostics").mkdir(parents=True)
    cases = {c["id"]: c for c in spec["cases"]}
    # Each job has its own tree, store and caches, so they can share the machine.
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = list(pool.map(lambda k: isolated(cases[k[0]], k[1], k[2], out), matrix(spec, wanted)))
    (out / "results.json").write_text(json.dumps({"results": results}, indent=1) + "\n")


def main(args):
    spec = json.loads((HERE / "cases.json").read_text())
    known = [c["id"] for c in spec["cases"]]
    if len(args) < 2 or args[0] not in ("run", "report") or args[1] in known or args[0] == "report" and args[2:]:
        sys.exit(__doc__)
    out = Path(args[1]).resolve()
    if set(args[2:]) - set(known):
        sys.exit(f"Choose from {known}")
    if args[0] == "run":
        run(spec, out, args[2:] or known)
    where = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    table = rows(spec, json.loads((out / "results.json").read_text())["results"], str(where))
    with (out / "controls.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    for r in table:
        print(f"{r['case_id']} {r['implementation']:15}{r['mutation_or_valid']:7}{r['first_detection']:13}"
              f"{r['safe_outcome']:13}{r['actual_behavior']}")


if __name__ == "__main__":
    main(sys.argv[1:])
