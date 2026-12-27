"""tally.py PROGRAM CORPUS CASES WORKLOADS OUT: run the count on every group of RULE.md and write the figures as JSON.

CORPUS is what adapters/block/freeze.py wrote, CASES what experiments/blocks/geth/run.sh wrote, and WORKLOADS what
experiments/workloads/fixtures/generate.py wrote. Two processes run at a time."""
import collections, concurrent.futures, itertools, json, pathlib, subprocess, sys

RAN, COPIED, MEASURED, CHECKED, HASHED, BALANCE = 1, 2, 4, 8, 16, 32
NEEDS = RAN | COPIED | MEASURED | CHECKED
# The contracts that every block calls, with the deposit contract.
SYSTEM = {"000f3df6d732807ef1319fb7b8bb8522d0beac02", "0000f90827f1c53a10cb7a02335b175320002935", "00000961ef480eb55e80d19ad83579a64c007002",
          "0000bbddc7ce488642fb579f8b00f3a590007251", "0000bff46984e3725691fa540a8c7589300d8282", "000064d678505ad48f8ccb093bc65613800e8282",
          "00000000219ab540356cbb839cbe05303d7705fa"}


def run(program, args, lines):
    done = subprocess.run([program, *args], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def figures(row):
    """What one test asked for. Everything in bytes has RULE.md's sizes."""
    n = collections.Counter(tests=1, blocks=row["blocks"], accounts=row["accounts"], slots=row["slots"], contracts=len(row["codes"]), lies=row["lies"])
    given = set()
    for uses, size, place, address in row["codes"]:
        n["code_bytes"] += size
        n["system"] += address in SYSTEM
        n["system_bytes"] += size if address in SYSTEM else 0
        n["distinct_codes"] += place not in given
        n["distinct_bytes"] += 0 if place in given else size
        given.add(place)
    kept = set()
    for uses, size, place, address in row["codes"]:
        if not uses & NEEDS:
            n["unneeded"] += 1
            n["unneeded_bytes"] += size
            why = "balance_and_hash" if uses & HASHED and uses & BALANCE else "hash" if uses & HASHED else "balance" if uses & BALANCE else "no_opcode"
            n["unneeded_" + why] += 1
            n["unneeded_bytes_" + why] += size
        elif place in kept:
            n["repeated"] += 1
            n["repeated_bytes"] += size
        else:
            kept.add(place)
        if uses & NEEDS == CHECKED:
            n["only_checked"] += 1
            n["only_checked_bytes"] += size
        if uses & NEEDS == MEASURED:
            n["only_measured"] += 1
            n["only_measured_bytes"] += size
    n["bytes"] = 72 * n["accounts"] + 32 * n["slots"] + n["code_bytes"]
    n["reads"] = n["accounts"] + n["slots"] + n["contracts"]
    n["with_unneeded"] = n["unneeded"] > 0
    return n


def shares(n):
    share = lambda part, whole: round(part / whole, 4) if whole else 0
    return {"share": share(n["unneeded_bytes"] + n["repeated_bytes"], n["bytes"]), "unneeded_share": share(n["unneeded_bytes"], n["bytes"]),
            "repeated_share": share(n["repeated_bytes"], n["bytes"]), "reads_share": share(n["unneeded"], n["reads"])}


def group(rows, names=None):
    """The sum of a group, and with the names of the test functions their mean with equal weight."""
    wrong = [r for r in rows if not r.get("ok")]
    total, by = collections.Counter(), collections.defaultdict(collections.Counter)
    for i, row in enumerate(rows):
        if row.get("ok"):
            one = figures(row)
            total += one
            if names: by[names[i]] += one
    out = {**dict(sorted(total.items())), **shares(total), "wrong": len(wrong), "wrong_examples": [[r["id"], r["wrong"]] for r in wrong[:5]]}
    if names:
        each = {name: shares(n) for name, n in by.items()}
        out["functions"] = len(each)
        out["mean"] = {k: round(sum(e[k] for e in each.values()) / len(each), 4) for k in ("share", "unneeded_share", "repeated_share", "reads_share")}
        out["functions_with_unneeded"] = sum(n["unneeded"] > 0 for n in by.values())
        top = sorted(by.items(), key=lambda kv: -kv[1]["unneeded"])[:8]
        out["most_unneeded"] = [[name, n["unneeded"], n["unneeded_bytes"], n["tests"]] for name, n in top]
    return out


def corpus(program, folder):
    """Every test with a valid block, with only those."""
    def batches():
        batch, size = [], 0
        with open(folder / "inputs.jsonl") as inputs, open(folder / "answers.jsonl") as answers:
            for a, b in zip(inputs, answers):
                test, answer = json.loads(a), json.loads(b)
                assert test["id"] == answer["id"]
                test["blocks"] = [block for block, bad in zip(test["blocks"], answer["blocks"], strict=True) if bad is None]
                if not test["blocks"]: continue
                line = json.dumps(test, separators=(",", ":"))
                batch.append((answer["test"].split("[")[0], line))
                size += len(line)
                if size > 50_000_000:
                    yield batch
                    batch, size = [], 0
        if batch: yield batch

    names, rows = [], []
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        todo = batches()
        while pair := list(itertools.islice(todo, 2)):
            for batch, got in zip(pair, pool.map(lambda b: run(program, [], [line for _, line in b]), pair)):
                assert len(got) == len(batch)
                names += [name for name, _ in batch]
                rows += got
    return group(rows, names)


def whole_block(path):
    """A case of experiments/blocks as a line of the corpus."""
    even = lambda text: "0x" + text[2:].zfill(len(text) - 2 + len(text) % 2)
    case = json.loads(path.read_text())
    pre = {a: {"nonce": even(v["nonce"]), "balance": even(v["balance"]), "code": v["code"],
               "storage": {even(k): even(x) for k, x in v["storage"].items()}} for a, v in case["pre"].items()}
    block = {"rlp": case["blocks"][0], "accessList": None, "fork": "Osaka", "blob": {"target": 6, "max": 9, "fraction": 5007716}}
    return json.dumps({"id": path.stem, "chainId": 1, "genesis": case["parent"], "pre": pre, "blocks": [block]}, separators=(",", ":"))


def main():
    program, folder, cases, workloads, out = sys.argv[1], *map(pathlib.Path, sys.argv[2:])
    result = {}
    for name in ("mixed", "spread"):
        line = whole_block(cases / f"{name}.json")
        (out.parent / f"{name}.line").write_text(line)
        result[name] = group(run(program, [], [line]))
    for name in ("eth", "transfer", "swap", "block"):
        result["workload " + name] = group(run(program, [name], (workloads / f"{name}.jsonl").read_text().splitlines()))
    for name in ("Osaka", "Amsterdam"): result[name] = corpus(program, folder / name)
    out.write_text(json.dumps(result, indent=1) + "\n")
    if any(g["wrong"] for g in result.values()): sys.exit("the count is wrong for some tests")


main()
