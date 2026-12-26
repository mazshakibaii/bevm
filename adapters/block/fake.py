#!/usr/bin/env python3
"""A fake engine that knows the answers, to test score.py with.

  python3 -B adapters/block/fake.py index CORPUS INDEX   note where each answer is, once
  --engine "python3 -B adapters/block/fake.py KIND INDEX [ID]"

KIND is right, or what to get wrong: accept (accepts every block), refuse (refuses every block, an invalid one for the right
reason), reason, account, slot, head, unsupported, missing or crash. With an ID, only that test is wrong.
"""
import json
from pathlib import Path
import sys


def index(corpus):
    places = {}
    for path in sorted(corpus.glob("*/answers.jsonl")):
        at = 0
        with path.open("rb") as f:
            for line in f:
                places[json.loads(line)["id"]] = [str(path.resolve()), at]
                at += len(line)
    return places


def flip(row, key):
    row[key] = hex(int(row.get(key, "0x0"), 16) ^ 1)


def reply(want, kind):
    blocks = [{"status": "invalid", "name": b[0]} if b else {"status": "accepted"} for b in want["blocks"]]
    head, post = want["head"], want["post"]
    if kind == "accept":
        blocks = [{"status": "accepted"} for _ in blocks]
    elif kind == "refuse":
        blocks = [{"status": "invalid", "name": b[0] if b else "REFUSED"} for b in want["blocks"]]
    elif kind == "reason":
        blocks = [{**b, "name": "WRONG_REASON"} if "name" in b else b for b in blocks]
    elif kind == "unsupported":
        blocks = [{"status": "unsupported", "reason": "planted"} for _ in blocks]
    elif kind == "head":
        head = f"0x{int(head, 16) ^ 1:064x}"
    elif kind == "account":
        flip(post[min(post)], "balance")
    elif kind == "slot":
        slots = next((a["storage"] for a in post.values() if a["storage"]), post[min(post)]["storage"])
        flip(slots, min(slots, default="0x00"))
    return {"id": want["id"], "blocks": blocks, "head": head, "post": post}


def main(kind, *args):
    if kind == "index":
        Path(args[1]).write_text(json.dumps(index(Path(args[0]))))
        return 0
    places, only = json.loads(Path(args[0]).read_text()), args[1:]
    for line in sys.stdin:
        number = json.loads(line)["id"]
        wrong = kind if not only or number in only else "right"
        if wrong == "crash":
            return 70
        if wrong != "missing":
            path, at = places[number]
            with open(path, "rb") as f:
                f.seek(at)
                print(json.dumps(reply(json.loads(f.readline()), wrong)))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
