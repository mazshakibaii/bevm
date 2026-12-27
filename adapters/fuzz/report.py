#!/usr/bin/env python3
"""Tell people about a night of fuzz.py. The replies in it come from other programs, so none of it reaches a shell.

`summary DIR` prints Markdown, also for a night that failed. `issues DIR` opens an issue through `gh`, in the repository
that GITHUB_REPOSITORY names, for each new difference that has no open one. All differences that may not be BEVM's alone
share one issue without details.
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
PRIVATE = "look-privately.json"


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
        yield f"## New differences: {len(night['new'])}\n\n| Engines | Difference | Transactions | Forks | First | Reduced case |\n|---|---|---:|---|---|---|"
        for x in night["new"]:
            yield f"| {code(', '.join(x['engines']))} | {code(x['difference'])} | {x['transactions']} | {', '.join(x['forks'])} | {code(x['first'])} | {code(x['file'])} |"
    elif not (folder / PRIVATE).exists():
        yield "## No new difference"
    if (folder / PRIVATE).exists():
        yield "\n## A difference needs a private look\n\nIt may be a bug of another project, so nothing here says more, and the counts are left out."
    if night:
        yield f"\nCommit {code(night['commit'])}, seed {code(night['seed'])}. The same cases again: `night NEW_DIR --again DIR`, with the files of this run in `DIR`."
    if not forks:
        return
    if not all("outcomes" in report for report in forks.values()):
        # Something was hidden, or the night was cut off before it knew.
        yield "\n| Fork | Cases |\n|---|---:|\n" + "\n".join(f"| {fork} | 0 to {report['generated'] - 1:,} |" for fork, report in forks.items())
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
        if "unreached" in report:
            yield f"| {fork} | {report['unreached']:,} not compared, no time left |" + " |" * (len(COLUMNS) + 1)
    for title, tally in (("Known differences, explained by `KNOWN` in `adapters/fuzz/fuzz.py`", known), ("Unsupported, so not compared", limits)):
        yield f"\n**{title}**\n\n| Compared with | Reason | Transactions |\n|---|---|---:|"
        for (name, text), n in tally.most_common():
            yield f"| {name} | {code(text)} | {n:,} |"


def marker(what):
    return "generated-transactions:" + hashlib.sha256(what.encode()).hexdigest()[:20]


def run():
    return "{GITHUB_SERVER_URL}/{GITHUB_REPOSITORY}/actions/runs/{GITHUB_RUN_ID}".format(**os.environ)


def body(night, new, saved):
    case = json.dumps({k: v for k, v in saved.items() if k != "case"}).replace("`", "\\u0060")
    return "\n".join([
        f"BEVM differs from {', '.join(map(code, new['engines']))} on a generated transaction, and the specification agrees with them.\n",
        f"- **Difference:** {code(new['difference'])}",
        f"- **Seen in:** {new['transactions']} transactions on {', '.join(new['forks'])}. The first is {code(new['first'])}",
        f"- **Commit:** {night['commit']}",
        f"- **Run:** {run()}, with every saved case for 90 days\n",
        "Another cause with the same words gets no issue of its own, so look at the other saved cases too.\n",
        "**Outcome.** BEVM is fixed, or the cause is one of `KNOWN` in `adapters/fuzz/fuzz.py` with a check that it explains the whole difference.\n",
        "**Replay.** Save the case and run `GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR replay CASE.json`, see `adapters/fuzz/README.md`.\n",
        f"```json\n{case}\n```" if len(case) < LONGEST else f"The case is too long for an issue. It is {code(new['file'])} in the run's artifact."])


def private_body(seed, commit):
    return "\n".join([
        "A generated transaction gave a difference that may not be BEVM's alone. It could be a bug of another project that its maintainers don't "
        "know yet, so this issue has no details. **Don't add any here.**\n",
        f"**Run:** {run()}. Its files stay for 90 days. While this issue is open, other nights with such a difference are red and open none.\n",
        "**Outcome.** Somebody has looked at it. A bug of another project went to that project in private, and one of BEVM's has its own issue.\n",
        "**Look at it.** This repeats the night on your machine and shows everything, see `adapters/fuzz/README.md`.\n",
        "```sh",
        f"git checkout {commit}",
        f"gh run download {os.environ['GITHUB_RUN_ID']} --name {seed} --dir NIGHT",
        "GETH=1 EELS=DIR bash adapters/fuzz/run.sh BUILD_DIR night NEW_DIR --again NIGHT",
        "```"])


def gh(*words, **fields):
    done = subprocess.run(["gh", "api", *words], input=json.dumps(fields) if fields else None, text=True, stdout=subprocess.PIPE, check=True)
    return done.stdout


def issues(folder):
    night, path = json.loads((folder / "night.json").read_text()), f"repos/{os.environ['GITHUB_REPOSITORY']}/issues"
    # Anyone can write an issue in a public repository, so only this workflow's own count.
    seen = [json.loads(line) for line in gh("--paginate", f"{path}?state=all&per_page=100", "--jq",
                                          '.[] | select(.user.login == "github-actions[bot]") | {number, state, body}').splitlines()]

    def number(what, state):
        return next((x["number"] for x in seen if x["state"] == state and marker(what) in (x["body"] or "")), None)

    def opened(what, title, text):
        before = number(what, "closed")
        text = f"<!-- {marker(what)} -->\n{text}" + (f"\n\nThe last issue about this was #{before}, which is closed." if before else "")
        return json.loads(gh(path, "--input", "-", title=title, body=text, labels=["needs-triage"]))["number"]

    saved = [json.loads((folder / x["file"]).read_text()) for x in night["new"]]
    if not all(x["ours"] for x in saved):
        sys.exit("This folder has differences that may not be BEVM's alone. They must not be public")
    if (folder / PRIVATE).exists():
        if old := number(PRIVATE, "open"):
            yield f"Issue {old} already asks for a private look"
        else:
            look = json.loads((folder / PRIVATE).read_text())
            yield f"Opened issue {opened(PRIVATE, 'Look privately at a night of generated transactions', private_body(**look))} for a private look"
    count = 0
    for new, case in zip(night["new"], saved):
        name = f"difference: {new['difference']}"
        if old := number(name, "open"):
            yield f"Issue {old} already has {new['difference']}"
        elif count == MOST:
            yield f"No issue for {new['difference']}, after {MOST} others"
        else:
            title = re.sub(r"[^ -~]|[@#`]", "?", f"BEVM differs from the specification on generated transactions: {new['difference']}")[:200]
            count += 1
            yield f"Opened issue {opened(name, title, body(night, new, case))} for {new['difference']}"


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("summary", "issues"):
        sys.exit(__doc__)
    for line in {"summary": summary, "issues": issues}[sys.argv[1]](Path(sys.argv[2])):
        print(line)
