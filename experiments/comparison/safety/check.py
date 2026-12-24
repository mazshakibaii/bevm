"""Build every predeclared case in Blood and Rust, run what compiles and compare with hand-worked states.

Usage: check.py NEW_DIR. Exit 0 only when every case is conclusive and matches cases.json.
"""
import json
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
SPEC = json.loads((HERE / "cases.json").read_text())


def select(text, case):
    """Lines tagged `//@CASE` replace those tagged `//@-CASE`. Other cases stay valid."""
    out = []
    for line in text.splitlines():
        code, tag, names = line.partition("//@")
        if tag:
            names = names.split()
            if "-" + case in names or (names[0][0] != "-" and case not in names):
                continue
        out.append(code.rstrip() if tag else line)
    return "\n".join(out) + "\n"


def call(args, cwd, env=None):
    done = subprocess.run([str(a) for a in args], cwd=cwd, env=env, text=True, capture_output=True, timeout=120)
    return done.returncode, done.stdout, done.stderr


def codes(language, text):
    """Distinct error codes. An error without a code stays visible as `uncoded`."""
    if language == "rust":
        found = re.findall(r"^error(?:\[(E\d+)\])?: (?!aborting|could not)", text, re.M)
        return sorted({c or "uncoded" for c in found})
    return sorted(set(re.findall(r"\berror\[([a-z_:]+)\]", text)))


def run(language, case, root, breakage=""):
    work = root / f"{case}-{language}{'-broken' if breakage else ''}"
    work.mkdir()
    ext = "rs" if language == "rust" else "blood"
    for name in ("host", "flow", "main"):
        (work / f"{name}.{ext}").write_text(select((HERE / language / f"{name}.{ext}").read_text(), case))
    with open(work / f"flow.{ext}", "a") as out:
        out.write(breakage)
    env = dict(os.environ)
    log = ""
    if language == "rust":
        steps = [["rustc", "--edition", "2024", "-O", "-Coverflow-checks=on", "main.rs", "-o", "main"]]
        lint = ["clippy-driver", "--edition", "2024", "-Dwarnings", "main.rs", "--emit=metadata", "-o", "lint.rmeta"]
    else:
        env["BLOOD_DB"] = str(work / "store")
        (work / "package.blood").write_text('Package {\n    name: "probe"\n    entry: "probe.main"\n    caps: []\n}\n')
        steps = [["blood", "check"], ["blood", "build", "probe.main", "--release", "-o", work / "main"]]
        lint = ["blood", "lint"]
    result = {"case": case, "language": language, "stage": "", "codes": [], "state": "", "lint": ""}
    for step in steps:
        status, out, err = call(step, work, env)
        log += f"$ {' '.join(map(str, step))}\n{out}{err}exit {status}\n"
        if status:
            result["codes"] = codes(language, out + err)
            # A refusal is exit 1 with a code. Anything else is a tool fault.
            result["stage"] = "compiler" if status == 1 and result["codes"] else "inconclusive"
            break
    else:
        status, out, err = call([work / "main"], work, env)
        log += f"$ main\n{out}{err}exit {status}\n"
        result["state"] = out.strip()
        right = out.strip() == SPEC["expected"]
        result["stage"] = "inconclusive" if status else "right state" if right else "differential"
        status, out, err = call(lint, work, env)
        log += f"$ {' '.join(lint)}\n{out}{err}exit {status}\n"
        result["lint"] = "clean" if status == 0 else "objects"
        if language == "rust":
            status, out, err = call(lint[:-3] + ["-Dclippy::wildcard_enum_match_arm"] + lint[-3:], work, env)
            result["lint"] += "" if status == 0 else ", opt-in wildcard lint objects"
            log += f"$ opt-in wildcard lint\n{out}{err}exit {status}\n"
    (work / "log").write_text(log)
    return result


def judge(result):
    """Empty when the result is what cases.json declared before any case was built."""
    case, language = result["case"], result["language"]
    if case in SPEC["valid"]:
        return "" if result["stage"] == "right state" and result["lint"] == "clean" else "valid program objected to or wrong"
    want = SPEC["mutants"][case]
    if result["stage"] != want["predict"]:
        return f"predicted {want['predict']}"
    if want["predict"] == "differential":
        return "" if result["state"] == want["wrong"] else f"predicted {want['wrong']}"
    return "" if set(result["codes"]) <= set(want[language]) else f"undeclared code, wanted {want[language]}"


def main():
    root = pathlib.Path(sys.argv[1]).resolve()
    root.mkdir(parents=True)
    bad = 0
    for case in [*SPEC["valid"], *SPEC["mutants"]]:
        for language in ("blood", "rust"):
            result = run(language, case, root)
            why = judge(result)
            bad += bool(why)
            print(f"{'BAD' if why else 'ok '} {case:4} {language:5} {result['stage']:12} "
                  f"{','.join(result['codes']) or result['state']} | lint: {result['lint'] or 'not reached'} {why}")
    # The judge must refuse an unrelated compile error, and a wrong state under a valid name.
    for language in ("blood", "rust"):
        broken = run(language, "A1", root, "\nfn broken( {\n")
        fine = judge({**broken, "case": "A1"})
        bad += not fine
        print(f"{'ok ' if fine else 'BAD'} control: unrelated error is no detection, {language} {broken['codes']}")
        spoiled = judge({"case": "BASE", "language": language, "stage": "differential", "lint": "clean"})
        bad += not spoiled
        print(f"{'ok ' if spoiled else 'BAD'} control: wrong state is refused, {language}")
    print(f"mismatches={bad}")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
