#!/usr/bin/env python3
"""Compare engine replies with the geth witness: python agree.py CASE.jsonl WITNESS.jsonl REPLIES.jsonl

Every transaction must match geth on gas, success, output, ordered logs and the whole allocation. The state root after each
transaction and the receipts root, bloom and gas of the block are then rebuilt from the engine's own replies with the
pinned Python trie and compared with geth's. Fees are checked against the inputs alone. Needs adapters/state/roots.py's
environment. Takes no timings.
"""
import json
from pathlib import Path
import sys

import rlp
from trie import HexaryTrie

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "adapters/state"))
import roots

FIELDS = {"id", "status", "output", "gasUsed", "success", "logs", "post"}


class Mismatch(Exception):
    pass


def expect(what, got, want):
    if type(got) is not type(want) or got != want:
        raise Mismatch(f"{what}: got {str(got)[:300]}, want {str(want)[:300]}")


def hexed(raw):
    return "0x" + raw.hex()


def number(text):
    return 0 if text == "0x" else int(text, 16)


def plain(post):
    """Integers for quantities and no zero slots, so spelling does not matter."""
    out = {}
    for a, x in post.items():
        expect("account fields", set(x), {"nonce", "balance", "code", "storage"})
        slots = {number(k): number(v) for k, v in x["storage"].items()}
        expect("one spelling per slot", len(slots), len(x["storage"]))
        out[a.lower()] = (number(x["nonce"]), number(x["balance"]), x["code"].lower(), {k: v for k, v in slots.items() if v})
    expect("one spelling per account", len(out), len(post))
    return out


def plain_logs(logs):
    return [(x["address"].lower(), [t.lower() for t in x["topics"]], x["data"].lower()) for x in logs]


def bloom_of(logs):
    bits = 0
    for log in logs:
        for item in [log["address"], *log["topics"]]:
            digest = roots.keccak(roots.raw(item))
            for i in (0, 2, 4):
                bits |= 1 << (int.from_bytes(digest[i:i + 2], "big") & 2047)
    return bits.to_bytes(256, "big")


def receipts_root(replies):
    """Root and block bloom of type 0 receipts, summing gas from the replies."""
    trie, used, block = HexaryTrie({}), 0, 0
    for i, r in enumerate(replies):
        used += r["gasUsed"]
        bloom = bloom_of(r["logs"])
        block |= int.from_bytes(bloom, "big")
        logs = [[roots.raw(x["address"]), [roots.raw(t) for t in x["topics"]], roots.raw(x["data"])] for x in r["logs"]]
        trie[rlp.encode(i)] = rlp.encode([int(r["success"]), used, bloom, logs])
    return trie.root_hash, block.to_bytes(256, "big")


def compare(rows, witness, replies):
    """The agreed block commitments, or Mismatch."""
    *truth, block = witness
    expect("witness rows", len(truth), len(rows))
    expect("replies", len(replies), len(rows) + 1)
    *replies, timing = replies
    expect("timing fields", set(timing), {"elapsedNs", "iterations", "gasUsed"})
    env = rows[0]["env"]
    limit, base, miner = number(env["currentGasLimit"]), number(env["currentBaseFee"]), env["currentCoinbase"].lower()
    before, used = plain(rows[0]["pre"]), 0
    for row, geth, got in zip(rows, truth, replies):
        at = row["id"]
        expect(f"{at} fields", set(got), FIELDS)
        for name, want in (("id", at), ("status", "accepted"), ("gasUsed", geth["gasUsed"]), ("success", geth["success"])):
            expect(f"{at} {name}", got[name], want)
        expect(f"{at} witness id", geth["id"], at)
        expect(f"{at} output", got["output"].lower(), geth["output"])
        expect(f"{at} logs", plain_logs(got["logs"]), plain_logs(geth["logs"]))
        after = plain(got["post"])
        want = plain(geth["post"])
        expect(f"{at} accounts", sorted(after), sorted(want))
        for a in want:
            expect(f"{at} account {a}", after[a], want[a])
        gas_limit, price = number(row["tx"]["gasLimit"]), number(row["tx"]["maxFeePerGas"])
        expect(f"{at} fits the block", used + gas_limit <= limit and got["gasUsed"] <= gas_limit, True)
        used += got["gasUsed"]
        expect(f"{at} cumulative gas", used, geth["cumulativeGasUsed"])
        # Nothing here pays the miner but tips, so wei may leave only as the burned base fee.
        burned = sum(x[1] for x in before.values()) - sum(x[1] for x in after.values())
        expect(f"{at} burn", burned, base * got["gasUsed"])
        tip = after.get(miner, (0, 0))[1] - before.get(miner, (0, 0))[1]
        expect(f"{at} tip", tip, (price - base) * got["gasUsed"])
        expect(f"{at} state root", hexed(roots.state_root(got["post"])), geth["stateRoot"])
        before = after
    root, bloom = receipts_root(replies)
    limits = sum(number(r["tx"]["gasLimit"]) for r in rows)
    for name, want in {"transactions": len(rows), "gasUsed": used, "gasLimitSum": limits, "blockGasLimit": limit,
                       "stateRoot": truth[-1]["stateRoot"], "receiptsRoot": hexed(root), "logsBloom": hexed(bloom)}.items():
        expect(f"block {name}", block[name], want)
    expect("sequence gas", timing["gasUsed"], used)
    return {"transactions": len(rows), "logs": sum(len(r["logs"]) for r in replies), "gasUsed": used, "gasLimitSum": limits,
            "blockGasLimit": limit, "stateRoot": block["stateRoot"], "receiptsRoot": block["receiptsRoot"]}


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("Usage: agree.py CASE.jsonl WITNESS.jsonl REPLIES.jsonl")
    try:
        files = [[json.loads(x) for x in Path(p).read_text().splitlines()] for p in sys.argv[1:]]
        print(json.dumps({"case": Path(sys.argv[1]).stem, "agrees": True, **compare(*files)}))
    except (Mismatch, KeyError, ValueError, TypeError, AttributeError, IndexError) as e:
        sys.exit(f"{Path(sys.argv[1]).stem}: {type(e).__name__}: {e}")
