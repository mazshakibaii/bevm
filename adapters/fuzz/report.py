#!/usr/bin/env python3
"""Tell people about a night of fuzz.py. The replies in it come from other programs, so none of it reaches a shell.

`summary DIR` prints Markdown, also for a night that failed. `issues DIR` opens an issue for each new difference that has
none yet, open or closed, through `gh`, in the repository that GITHUB_REPOSITORY names.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ENGINES = {"outcomes": "REVM", "geth": "Geth", "eelsSample": "EELS, a sample"}
COLUMNS = ("agrees", "refused", "unnamed", "known", "unsupported", "differs")
# More than this many new kinds in one night have a common cause, most likely. The rest wait for the next night.
MOST = 5
# GitHub takes 65,536 characters.
LONGEST = 55_000


def code(text):
    """Text that Markdown can't read as anything else."""
    return "`" + re.sub(r"[^ -~]|[`|]", "?", str(text)) + "`"


def summary(folder):
    # fuzz.py writes it last, and one file for each fork before it.
    done = folder / "night.json"
    night = json.loads(done.read_text()) if done.exists() else None
    forks = night["forks"] if night else {p.stem: json.loads(p.read_text()) for p in folder.glob("*.json") if p.stem.isalpha()}
    if not night:
        yield "## The run failed\n\nThis is neither a difference nor a clean night. The log of the red step has the reason."
    elif night["new"]:
        yield f"## {len(night['new'])} new kinds of difference\n\n| Engine | Difference | Transactions | Forks | First | Reduced case |\n|---|---|---:|---|---|---|"
        for x in night["new"]:
            yield f"| {code(x['engine'])} | {code(x['difference'])} | {x['transactions']} | {', '.join(x['forks'])} | {code(x['first'])} | {code(x['file'])} |"
    else:
        yield "## No new difference"
    if night:
        yield f"\nCommit {code(night['commit'])}, seed {code(night['seed'])}. The same cases again: `run --fork FORK --seed SEED --cases N --batch 50`."
    if not forks:
        return
    yield f"\n| Fork | Cases | Compared with | {' | '.join(COLUMNS)} |\n|---|---:|---|{'---:|' * len(COLUMNS)}"
    known, limits = Counter(), Counter()
    for fork, report in forks.items():
        for key, name in ENGINES.items():
            outcomes = report.get(key)
            if outcomes is None:
                continue
            counts = " | ".join(f"{outcomes.get(c, {}).get('total', 0):,}" for c in COLUMNS)
            yield f"| {fork} | 0 to {report['generated'] - 1:,} | {name} | {counts} |"
            for tally, outcome, part in ((known, "known", lambda text: text.split(": ")[0]), (limits, "unsupported", str)):
                for text, n in outcomes.get(outcome, {}).items():
                    if text != "total":
                        tally[name, part(text)] += n
    for title, tally in (("Known differences, explained by `KNOWN` in `adapters/fuzz/fuzz.py`", known), ("Unsupported, so not compared", limits)):
        yield f"\n**{title}**\n\n| Compared with | Reason | Transactions |\n|---|---|---:|"
        for (name, text), n in tally.most_common():
            yield f"| {name} | {code(text)} | {n:,} |"


def marker(new):
    return "generated-transactions:" + hashlib.sha256(f"{new['engine']}: {new['difference']}".encode()).hexdigest()[:20]


def body(folder, night, new):
    saved = json.loads((folder / new["file"]).read_text())
    case = json.dumps({k: v for k, v in saved.items() if k != "case"}).replace("`", "\\u0060")
    sides = saved.get("eelsAgreesWith")
    run = "{GITHUB_SERVER_URL}/{GITHUB_REPOSITORY}/actions/runs/{GITHUB_RUN_ID}".format(**os.environ)
    return "\n".join([
        f"<!-- {marker(new)} -->",
        f"BEVM and {code(new['engine'])} differ on a generated transaction, and no known cause explains all of it.\n",
        f"- **Difference:** {code(new['difference'])}",
        f"- **Seen in:** {new['transactions']} transactions on {', '.join(new['forks'])}. The first is {code(new['first'])}",
        *([f"- **The specification agrees with:** {code(' and '.join(sides) or 'neither')}"] if sides is not None else []),
        f"- **Commit:** {night['commit']}",
        f"- **Run:** {run}, with every saved case for 90 days\n",
        "Another cause with the same words gets no issue of its own, so look at the other saved cases too.\n",
        "**Outcome.** BEVM is fixed, or the cause is one of `KNOWN` in `adapters/fuzz/fuzz.py` with a check that it explains the whole difference.\n",
        "**Replay.** Save the case and run `GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR replay CASE.json`, see `adapters/fuzz/README.md`.\n",
        f"```json\n{case}\n```" if len(case) < LONGEST else f"The case is too long for an issue. It is {code(new['file'])} in the run's artifact."])


def gh(*words, **fields):
    done = subprocess.run(["gh", "api", *words], input=json.dumps(fields) if fields else None, text=True, stdout=subprocess.PIPE, check=True)
    return done.stdout


def issues(folder):
    night, path = json.loads((folder / "night.json").read_text()), f"repos/{os.environ['GITHUB_REPOSITORY']}/issues"
    # Anyone can write an issue in a public repository, so only this workflow's own count.
    seen = [json.loads(line) for line in gh("--paginate", f"{path}?state=all&per_page=100", "--jq",
                                          '.[] | select(.user.login == "github-actions[bot]") | {number, state, body}').splitlines()]
    opened = 0
    for new in night["new"]:
        name = f"{new['engine']}: {new['difference']}"
        old = next((x for x in seen if marker(new) in (x["body"] or "")), None)
        if old:
            yield f"Issue {old['number']} ({old['state']}) already has {name}"
        elif opened == MOST:
            yield f"No issue for {name}, after {MOST} others"
        else:
            title = re.sub(r"[^ -~]|[@#`]", "?", f"Explain a difference from {new['engine']} on generated transactions: {new['difference']}")[:200]
            number = json.loads(gh(path, "--input", "-", title=title, body=body(folder, night, new), labels=["needs-triage"]))["number"]
            opened += 1
            yield f"Opened issue {number} for {name}"


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("summary", "issues"):
        sys.exit(__doc__)
    for line in {"summary": summary, "issues": issues}[sys.argv[1]](Path(sys.argv[2])):
        print(line)
