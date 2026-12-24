"""S04 runner. Builds every frozen case with the real compilers and records the first stage to object.
Usage: controls.py run [CASE...]    needs Blood on PATH, BLOOD_LIBLLVM, cargo, clippy and the x86_64-unknown-none target
       controls.py report           rebuilds controls.csv from results.json"""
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
EVIDENCE = ROOT / "evidence/S04"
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
        "compile_bare": [CARGO + ["check", "-p", "frame", "--target", "x86_64-unknown-none"]],
        # Third-party dependencies are not linted, so the helper is left out.
        "lint": [CARGO + ["clippy", "-p", "host", "-p", "frame", "-p", "run", "--no-deps", "--", "-D", "warnings"]],
        "run": [["./target/release/run"]],
    },
}


class Inconclusive(Exception):
    """A tool failed for some other reason. This is never counted as a rejection."""


def source(case, implementation):
    return HERE / "cases" / f"{case}.{implementation}.txt"


def render(text, variant):
    """Keep the lines tagged for this variant and drop the other variant's lines."""
    other = {"valid": "//@mutant", "mutant": "//@valid"}[variant]
    lines = [line for line in text.splitlines() if not line.endswith(other)]
    return "\n".join(line.removesuffix(f" //@{variant}") for line in lines) + "\n"


def classify(stages, expected, cause, rolled_back=None):
    """First stage to object, and whether the state left behind is right when the program does run."""
    first = None
    for name in ("compile", "compile_bare", "lint"):
        if name in stages and stages[name]["exit"]:
            if not re.search(cause, stages[name]["log"]):
                raise Inconclusive(f"{name} failed without {cause}: {stages[name]['log'][-800:]}")
            first = first or ("lint" if name == "lint" else "compiler")
    if "run" not in stages:
        return {"first_detection": first, "safe": "yes", "actual": "not built"}
    if stages["run"]["exit"]:
        return {"first_detection": first or "runtime", "safe": "yes", "actual": f"exit {stages['run']['exit']}"}
    slot = int(re.fullmatch(r"slot=(\d+)\n", stages["run"]["log"])[1])
    safe = "yes" if slot == expected else "rolled_back" if slot == rolled_back else "no"
    return {"first_detection": first or ("none" if safe == "yes" else "differential"), "safe": safe,
            "actual": f"slot={slot}"}


def verdict(variant, got):
    if variant == "valid":
        return "valid_accepted" if got["first_detection"] == "none" else "valid_rejected"
    if got["first_detection"] in ("compiler", "lint"):
        return f"rejected_by_{got['first_detection']}"
    return {"yes": "prevented_by_automatic_rollback", "rolled_back": "lost_write_found_by_oracle"}.get(got["safe"], "wrong_state_found_by_oracle")


def rows(spec, results):
    cases = {c["id"]: c for c in spec["cases"]}
    # One worker session shared evenly by the full table. It is an allocation, not a measurement per case.
    total = 2 * sum(len(c["implementations"]) for c in spec["cases"])
    minutes = f"{spec['session_minutes'] / total:.2f}"
    out = []
    for r in results:
        case, implementation, variant = cases[r["case"]], r["implementation"], r["variant"]
        # Only a forgotten close can roll back by itself. In W1 the same value comes from an explicit discard.
        rolled_back = spec["start"]["slot"] if case["family"] == "dropped" else None
        cause = spec["causes"][implementation][case["id"][0]]
        got = classify(r["stages"], case["expected"], cause, rolled_back)
        name = f"{case['id']}.{implementation}"
        twin = "mutant" if variant == "valid" else "valid"
        rejected = [s for s in ("compile", "compile_bare", "lint") if r["stages"].get(s, {}).get("exit")]
        out.append({
            "run_id": "S04", "control_id": case["control"], "case_id": case["id"], "twin_id": f"{name}.{twin}",
            "implementation": implementation, "build": "release", "mutation_or_valid": variant,
            "expected_behavior": f"slot={case['expected']}",
            "actual_behavior": "; ".join([got["actual"]] + [f"{s} rejects" for s in rejected]),
            "first_detection": got["first_detection"], "safe_outcome": got["safe"],
            "false_positive": ("no" if verdict(variant, got) == "valid_accepted" else "yes") if variant == "valid" else "n/a",
            "seed": "n/a", "bound": "one fixed input", "classification": verdict(variant, got),
            "diagnostic_path": f"evidence/S04/diagnostics/{name}.{variant}.log",
            "replay_command": f"python3 -B experiments/controls/controls.py run {case['id']}",
            "engineering_minutes": minutes, "review_minutes": "", "reviewer": "",
        })
    return out


def run_case(case, implementation, variant, work):
    language = implementation.split("_")[0]
    tree = work / "tree"
    shutil.copytree(HERE / language, tree, ignore=shutil.ignore_patterns("target", ".blood"))
    module = "helper" if case["id"] in ("C2", "X2") else "frame"
    path = tree / module / (f"{module}.blood" if language == "blood" else "src/lib.rs")
    path.write_text(render(source(case["id"], implementation).read_text(), variant))
    env = {**os.environ, "BLOOD_DB": str(work / "store"), "BLOOD_OBJ_CACHE": str(work / "cache/objs"),
           "XDG_CACHE_HOME": str(work / "cache"), "XDG_STATE_HOME": str(work / "state"),
           "BLOOD_TOOLCHAIN": "local", "BLOOD_TOOLCHAIN_AUTO": "0", "BLOOD_OFFLINE": "1", "BLOOD_CALLS": "off",
           "BLOOD_NO_VERDICT_CACHE": "1", "BLOOD_CC": "clang-18", "CARGO_TARGET_DIR": str(tree / "target")}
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
    (EVIDENCE / "diagnostics" / f"{name}.log").write_text(f"# {name}\n" + "\n".join(transcript))
    return {"case": case["id"], "implementation": implementation, "variant": variant, "stages": stages}


def isolated(case, implementation, variant):
    with tempfile.TemporaryDirectory() as temp:
        return run_case(case, implementation, variant, Path(temp))


def main(args):
    spec = json.loads((HERE / "cases.json").read_text())
    store = EVIDENCE / "results.json"
    if args[:1] == ["run"]:
        if not os.path.isfile(os.environ.get("BLOOD_LIBLLVM", "")):
            sys.exit("Set BLOOD_LIBLLVM to libLLVM.so.20.1. Another version changes the native code")
        known = [c["id"] for c in spec["cases"]]
        if set(args[1:]) - set(known):
            sys.exit(f"Choose from {known}")
        wanted = args[1:] or known
        (EVIDENCE / "diagnostics").mkdir(parents=True, exist_ok=True)
        old = json.loads(store.read_text())["results"] if store.exists() else []
        results = {(r["case"], r["implementation"], r["variant"]): r for r in old}
        jobs = [(c, i, v) for c in spec["cases"] if c["id"] in wanted for i in c["implementations"]
                for v in ("valid", "mutant")]
        # Each job has its own tree, store and caches, so they can share the machine.
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            for r in pool.map(lambda job: isolated(*job), jobs):
                results[r["case"], r["implementation"], r["variant"]] = r
        order = [(c["id"], i, v) for c in spec["cases"] for i in c["implementations"] for v in ("valid", "mutant")]
        store.write_text(json.dumps({"results": [results[k] for k in order if k in results]}, indent=1) + "\n")
    elif args != ["report"]:
        sys.exit(__doc__)
    table = rows(spec, json.loads(store.read_text())["results"])
    with (EVIDENCE / "controls.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    for r in table:
        print(f"{r['case_id']} {r['implementation']:15}{r['mutation_or_valid']:7}{r['first_detection']:13}"
              f"{r['safe_outcome']:12}{r['actual_behavior']}")


if __name__ == "__main__":
    main(sys.argv[1:])
