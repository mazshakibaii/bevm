"""The built `bevm diff` at its command line. test.sh builds the programs that this names and runs it.

Each side of a comparison must be the reply of bevm-signed for that fork. The transactions are signed cases of the frozen Osaka and
Amsterdam corpora, evenly spread over each. adapters/state/blood.py decodes them and recovers their signers in Python, because
`bevm diff` takes a transaction without a signature. The other fork's block fields are written here and not by the program.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "adapters/state"))
import blood

S = Path(os.environ["S"])
EXAMPLE = ROOT / "standalone/diff/transfer.json"
GUIDES = ROOT / "docs/fork-diff.md", ROOT / "apps/docs/content/docs/fork-diff.mdx"
CASES = 400
# A legacy signature may name its chain since Spurious Dragon, so an older fork could refuse a signature that `bevm diff` never sees.
FORKS = {"spuriousdragon": "SpuriousDragon", "byzantium": "Byzantium", "petersburg": "ConstantinopleFix", "istanbul": "Istanbul", "berlin": "Berlin",
         "london": "London", "paris": "Paris", "shanghai": "Shanghai", "cancun": "Cancun", "prague": "Prague", "osaka": "Osaka", "amsterdam": "Amsterdam"}
FIELDS = {"currentBaseFee": "london", "currentRandom": "paris", "currentExcessBlobGas": "cancun", "slotNumber": "amsterdam"}
ALWAYS = ("currentCoinbase", "currentGasLimit", "currentNumber", "currentTimestamp", "currentDifficulty")


def diff(path, old, new, *args, **options):
    return subprocess.run([os.environ["BEVM_DIFF"], "diff", str(path), "--from", old, "--to", new, *args],
                          text=True, stdout=options.pop("stdout", subprocess.PIPE), stderr=subprocess.PIPE, timeout=120, **options)


def signed(rows):
    done = subprocess.run([os.environ["BEVM_SIGNED"]], input="".join(json.dumps(r) + "\n" for r in rows), text=True, capture_output=True, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


def env_on(env, fork):
    order = list(FORKS)
    return {k: env[k] for k in ALWAYS} | {k: env.get(k, "0x00") for k, since in FIELDS.items() if order.index(fork) >= order.index(since)}


def sample(folder):
    """(position in the corpus, case, its unsigned transaction): evenly spread, moving on from a case that nobody signed."""
    lines = (S / folder / "inputs.jsonl").read_text().splitlines()
    cases = [json.loads(line) for line in lines]
    decoded = blood.decode(shlex.quote(os.environ["TX_DECODE"]), cases, 120)
    picked, at = [], 0
    for n in range(CASES):
        at = max(at, n * len(cases) // CASES)
        while True:
            refused, request = blood.prepare(cases[at], decoded[at])
            at += 1
            if request and not (refused and refused["reason"] in blood.SENDER):
                break
        picked.append((at - 1, cases[at - 1], request["tx"]))
    return len(cases), picked


class Corpora(unittest.TestCase):
    def check(self, folder, own, main):
        """Every second case runs on the other of the two newest forks, and the rest take turns with the older ones."""
        total, picked = sample(folder)
        older = [fork for fork in FORKS if fork not in (own, main)]
        others = [main if n % 2 == 0 else older[n // 2 % len(older)] for n in range(len(picked))]
        rows = [{"id": fork, "fork": FORKS[fork], "env": env_on(case["env"], fork), "pre": case["pre"], "txbytes": case["txbytes"]}
                for (_, case, _), other in zip(picked, others) for fork in (own, other)]
        want = signed(rows)
        with tempfile.TemporaryDirectory() as folder_name, ThreadPoolExecutor(2) as pool:
            def run(n):
                _, case, tx = picked[n]
                path = Path(folder_name) / f"{n}.json"
                path.write_text(json.dumps({"env": case["env"], "pre": case["pre"], "tx": tx}))
                return diff(path, own, others[n], "--json")
            done = list(pool.map(run, range(len(picked))))
        verdicts = {"same": 0, "different": 0, "unsupported": 0}
        for n, run in enumerate(done):
            old, new = want[2 * n], want[2 * n + 1]
            with self.subTest(position=picked[n][0], forks=(own, others[n])):
                self.assertIn(run.returncode, (0, 1, 3), run.stderr)
                got = json.loads(run.stdout)
                self.assertEqual((got["from"], got["to"]), (old, new))
                bare = [{k: v for k, v in side.items() if k != "id"} for side in (old, new)]
                if "unsupported" in (old["status"], new["status"]):
                    self.assertEqual((run.returncode, got["result"]), (3, "unsupported"))
                    self.assertNotIn("differences", got)
                else:
                    # bevm-signed doesn't show the state gas, so that alone may differ.
                    shown = [d for d in got["differences"] if d["field"] != "stateGas"]
                    self.assertEqual(bool(shown), bare[0] != bare[1])
                    self.assertEqual((run.returncode, got["result"]), (1, "different") if got["differences"] else (0, "same"))
                verdicts[got["result"]] += 1
        self.assertEqual(len(done), CASES)
        self.assertGreater(min(verdicts["same"], verdicts["different"]), 0)
        print(f"\ncorpus {own}: {len(done)} of {total} cases, from {picked[0][0]} to {picked[-1][0]}: {verdicts}", file=sys.stderr)

    def test_osaka(self):
        self.check("corpus29", "osaka", "amsterdam")

    def test_amsterdam(self):
        self.check("amsterdam", "amsterdam", "osaka")


class Command(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "tx.json"

    def example(self, **tx):
        case = json.loads(EXAMPLE.read_text())
        case["tx"] |= tx
        self.path.write_text(json.dumps(case))
        return self.path

    def test_the_guides_show_what_the_example_prints(self):
        done = diff(EXAMPLE, "osaka", "amsterdam")
        self.assertEqual((done.returncode, done.stderr), (1, ""))
        for guide in GUIDES:
            with self.subTest(guide.name):
                self.assertIn(f"```text\n{done.stdout}```\n", guide.read_text())

    def test_the_table_of_issue_143(self):
        # diff_tests.blood works these out from the EIPs.
        fields = {d["field"]: (d["from"], d["to"]) for d in json.loads(diff(self.example(), "osaka", "amsterdam", "--json").stdout)["differences"]}
        self.assertEqual({k: fields.get(k) for k in ("result", "gasUsed", "stateGas", "logs")},
                         {"result": None, "gasUsed": ("21000", "204600"), "stateGas": ("0", "183600"), "logs": ("0", "1")})
        fields = {d["field"]: (d["from"], d["to"]) for d in json.loads(diff(self.example(gasLimit="0x5208"), "osaka", "amsterdam", "--json").stdout)["differences"]}
        self.assertEqual(fields["result"], ("success", "failure"))

    def test_every_outcome_has_its_own_exit_status(self):
        same = diff(self.example(), "prague", "osaka")
        self.assertEqual((same.returncode, "Nothing differs." in same.stdout), (0, True))
        self.assertEqual(diff(self.example(), "osaka", "amsterdam").returncode, 1)
        with open("/dev/full", "w") as full:
            self.assertEqual(diff(self.example(), "osaka", "amsterdam", stdout=full).returncode, 4)
        # SLOTNUM, which fails on Osaka, then BLOCKHASH of block 0 from block 1. The file has no block hashes.
        case = json.loads(EXAMPLE.read_text())
        case["pre"][case["tx"]["to"]] = {"nonce": "0x1", "balance": "0x0", "code": "0x4b505f4000", "storage": {}}
        self.path.write_text(json.dumps(case))
        limit = diff(self.path, "osaka", "amsterdam")
        self.assertEqual((limit.returncode, limit.stderr), (3, ""))
        self.assertIn("No comparison", limit.stdout)
        self.assertIn("amsterdam: unsupported", limit.stdout)
        self.assertNotIn("osaka:", limit.stdout)
        self.assertNotIn("->", limit.stdout)

    def test_bad_input_prints_no_result(self):
        self.example(value="1")
        for path, args, why in ((self.path, (), "tx.value must be 0x and hex digits"), (self.path.with_name("none"), (), "cannot read"),
                                (EXAMPLE, ("--skip", "gas"), "--skip takes"), (EXAMPLE, ("--other",), "unknown option")):
            with self.subTest(why):
                done = diff(path, "osaka", "amsterdam", "--json", *args)
                self.assertEqual((done.returncode, done.stdout), (2, ""))
                self.assertIn(why, done.stderr)

    def test_a_simulation_says_so(self):
        self.assertIn("refused, NONCE_MISMATCH_TOO_HIGH", diff(self.example(nonce="0x5"), "osaka", "amsterdam").stdout)
        done = diff(self.path, "osaka", "amsterdam", "--skip", "nonce")
        self.assertIn("amsterdam: succeeds, gas used 204600", done.stdout)
        self.assertIn("A simulation, not an Ethereum result. Skipped checks: nonce", done.stdout)


if __name__ == "__main__":
    unittest.main()
