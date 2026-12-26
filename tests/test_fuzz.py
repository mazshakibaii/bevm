"""Issue 101 checks at the command line of adapters/fuzz/fuzz.py.

The fake engines answer from the input alone, so each expected count follows from what the fake was told to do.
Needs TX_PYTHON, see adapters/tx/README.md. The real run needs TX_DECODE, BEVM_TX, ETH_TRIE, NATIVE_PRECOMPILE and STATE_REFERENCE.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_tx import LIBRARIES, PYTHON

ROOT = Path(__file__).resolve().parents[1]
FUZZ = ROOT / "adapters/fuzz/fuzz.py"
REAL = {n: os.environ.get(n) for n in ("TX_DECODE", "BEVM_TX", "ETH_TRIE", "NATIVE_PRECOMPILE", "STATE_REFERENCE")}
SENDER = "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"
# Two disagreements with REVM that evidence/engine-fuzz/report.md explains: which fault of several is named, and EIP-7610.
KNOWN = "refusal: |account with only storage: "
# Accepts everything and changes nothing. The mode says which cases go wrong, and how.
ENGINE = """
import json, sys
mode, word = sys.argv[1:]
for line in sys.stdin:
    row = json.loads(line)
    codes = [bytes.fromhex(x["code"][2:]) for x in row["pre"].values()]
    reply = {"id": row["id"], "status": "accepted", "output": "0x", "gasUsed": 21000, "success": True, "logs": [], "post": row["pre"]}
    if mode == "gas" and any(bytes.fromhex(word) in code for code in codes):
        reply["gasUsed"] += 1
    if mode == "lone" and any(x["storage"] and x["nonce"] == "0x00" and x["code"] == "0x" for x in row["pre"].values()):
        reply["gasUsed"] += 1
    if mode == "status" and row["id"].endswith("7"):
        reply = {"id": row["id"], "status": word.split(":")[0], "reason": word.split(":")[1]}
    if mode == "crash" and row["id"] == word:
        sys.exit(70)
    if mode == "drop" and row["id"] == word:
        continue
    print(json.dumps(reply))
"""
ROOTS = """
import json, sys
for line in sys.stdin:
    print(json.dumps({"id": json.loads(line)["id"], "stateRoot": "0x" + sys.argv[1] * 32, "logsHash": "0x" + "00" * 32}))
"""


def quote(*words):
    return shlex.join(map(str, words))


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

    def start(self, action, commands, *switches):
        flags = [word for name, command in commands.items() for word in (f"--{name}", command)]
        return subprocess.run([PYTHON, "-B", FUZZ, action, *flags, *map(str, switches)], text=True, capture_output=True, cwd=ROOT, timeout=600)

    def summary(self, done, code):
        self.assertEqual(done.returncode, code, done.stdout[-3000:] + done.stderr[-3000:])
        return json.loads(done.stdout)


@unittest.skipUnless(LIBRARIES, "TX_PYTHON lacks adapters/tx/requirements.txt")
class Tool(Folder):
    def setUp(self):
        super().setUp()
        for name, text in (("engine", ENGINE), ("roots", ROOTS)):
            (self.temp / name).write_text(text)

    def commands(self, mode="same", word="", root="00"):
        python = [sys.executable, "-B"]
        return {"bevm": quote(*python, self.temp / "engine", mode, word), "revm": quote(*python, self.temp / "engine", "same", ""),
                "check-roots": quote(*python, self.temp / "roots", root), "roots": quote(*python, self.temp / "roots", "00")}

    def fuzz(self, code, *switches, **mode):
        done = self.start("run", self.commands(**mode), self.temp / "out", "--cases", 40, "--batch", 16, "--edges", 0, *switches)
        return self.summary(done, code)

    def files(self):
        return {p.name: json.loads(p.read_text()) for p in (self.temp / "out").glob("*.json") if p.name != "summary.json"}

    def script(self, text):
        done = subprocess.run([PYTHON, "-B", "-c", text], text=True, capture_output=True, cwd=ROOT / "adapters/fuzz")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()

    def test_agreement_covers_every_case_and_saves_nothing(self):
        report = self.fuzz(0)
        self.assertEqual((report["transactions"], report["outcomes"]), (40, {"agrees": {"total": 40, "success": 40}}))
        self.assertEqual(self.files(), {})

    def test_an_unsupported_case_stays_in_the_total_under_its_reason(self):
        report = self.fuzz(0, mode="status", word="unsupported:opcode 0xf1")
        self.assertEqual(report["transactions"], 40)
        self.assertEqual(report["outcomes"], {"agrees": {"total": 36, "success": 36}, "unsupported": {"total": 4, "bevm: opcode N": 4}})

    def test_a_refusal_by_one_engine_differs(self):
        report = self.fuzz(1, "--shrink", 0, mode="status", word="invalid:NONCE_IS_MAX")
        self.assertEqual(report["outcomes"]["differs"], {"total": 4, "bevm invalid NONCE_IS_MAX, revm accepted": 4})
        # Three of the four are kept, by the default of --keep.
        self.assertEqual(len(self.files()), 3)

    def test_a_known_difference_is_counted_and_not_saved(self):
        report = self.fuzz(0, "--known", "bevm invalid", mode="status", word="invalid:NONCE_IS_MAX")
        self.assertEqual(report["outcomes"]["known"], {"total": 4, "bevm invalid NONCE_IS_MAX, revm accepted": 4})
        self.assertEqual(self.files(), {})

    def test_a_state_root_differs_even_if_the_allocations_agree(self):
        report = self.fuzz(1, "--shrink", 0, root="01")
        self.assertEqual(report["outcomes"], {"differs": {"total": 40, "stateRoot": 40}})

    def test_a_crash_and_a_missing_reply_name_their_case(self):
        for mode, reason in (("crash", "crash: exit status N"), ("drop", "garbage: replies are missing or extra")):
            with self.subTest(mode):
                report = self.fuzz(1, "--shrink", 0, mode=mode, word="1:21")
                self.assertEqual(report["outcomes"], {"agrees": {"total": 39, "success": 39}, "differs": {"total": 1, f"bevm broken: {reason}": 1}})
                self.assertEqual(report["firstDifference"], "1:21")
                shutil.rmtree(self.temp / "out")

    def test_a_difference_is_cut_down_and_replays_alone(self):
        # LOG4 in any account's code costs this engine one gas more.
        self.fuzz(1, "--keep", 1, mode="gas", word="a4")
        saved = self.files()
        small = next(v for k, v in saved.items() if k.endswith("-small.json"))
        self.assertEqual((len(saved), small["difference"]), (2, "gasUsed"))
        self.assertEqual([x["code"] for x in small["case"]["pre"].values()], ["0xa4"])
        self.assertEqual((small["case"]["tx"]["data"], small["case"]["tx"]["type"]), ("0x", 0))
        paths = [self.temp / "out" / name for name in saved]
        self.assertEqual(self.start("replay", self.commands("gas", "a4"), *paths).returncode, 1)
        self.assertEqual(self.start("replay", self.commands(), *paths).returncode, 0)

    def test_a_seed_and_a_number_name_one_case(self):
        text = "import generate as g, hashlib, json; print(*(hashlib.sha256(json.dumps(g.row(g.make(s, n))).encode()).hexdigest() for s, n in {}), sep='\\n')"
        first, again = self.script(text.format("(('1', 5), ('1', 6), ('2', 5))")), self.script(text.format("(('1', 6), ('1', 5))"))
        self.assertEqual((len(set(first)), again), (3, [first[1], first[0]]))

    def test_every_type_is_signed_by_the_toy_key(self):
        lines = self.script("""
import generate as g, oracle
seen = {}
for n in range(200):
    tx = g.make("sign", n)["tx"]
    if not {"fault", "damage"} & set(tx) and tx["chainId"] == 1:
        raw = g.encode(tx)
        fields = {k: g.hexed(v) for k, v in zip(oracle.LAYOUT[tx["type"]], oracle.raw_items(raw, tx["type"])) if isinstance(v, bytes)}
        seen.setdefault(tx["type"], set()).add(oracle.recover_sender(raw, {"type": tx["type"], **fields}))
print(sorted(seen), *set().union(*seen.values()))""")
        self.assertEqual(lines, [f"[0, 1, 2, 3, 4] {SENDER}"])

    def test_no_state_holds_more_than_256_bits(self):
        # The transaction may ask for more. The account and the block cannot hold it.
        lines = self.script("""
import generate as g
tx = {"type": 0, "gasPrice": 1 << 256, "gasLimit": 1, "value": 1 << 256}
case, sender = {"env": {}, "tx": tx}, {}
g.fault_funds(None, case, sender), g.fault_fee(None, case, sender)
print(int(sender["balance"], 16) <= g.U256, int(case["env"]["currentBaseFee"], 16) <= g.U256)""")
        self.assertEqual(lines, ["True True"])

    def test_only_a_difference_that_needs_the_storage_is_put_down_to_it(self):
        # Of the first 40 cases some have an account with only storage. This engine is wrong about the gas of all of them.
        report = self.fuzz(1, "--shrink", 0, mode="gas", word="")
        self.assertEqual(report["outcomes"], {"differs": {"total": 40, "gasUsed": 40}})
        shutil.rmtree(self.temp / "out")
        # This one is wrong only where such an account has its storage.
        known = self.fuzz(0, "--known", KNOWN, mode="lone")["outcomes"]["known"]
        self.assertEqual(known, {"total": known["total"], "account with only storage: gasUsed": known["total"]})

    def test_intrinsic_gas(self):
        # 21000 + 16 * 2 + 4, a creation's 32000 + 2, an address with two slots, and a tuple. The floor is 10 a token.
        lines = self.script("""
import generate as g
print(g.intrinsic({"to": "0x", "data": "0x11ff00"}), g.intrinsic({"to": "0x11", "data": "0x", "accessList": [["", ["", ""]]], "authorizationList": [0]}))""")
        self.assertEqual(lines, ["(53038, 21090) (52200, 21000)"])


class Sources(unittest.TestCase):
    """What run.sh and faults.sh change in a copy of the current sources still fits them."""

    def test_the_coverage_patch_fits_the_reference_adapter(self):
        done = subprocess.run(["patch", "--dry-run", "--force", "-p1", "-d", ROOT / "adapters/state/revm", "-i", ROOT / "adapters/fuzz/coverage.patch"],
                              text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_each_planted_fault_changes_one_line_of_the_engine(self):
        faults = re.findall(r"^ *fault (\S+) (\S+) '(.*)'$", (ROOT / "adapters/fuzz/faults.sh").read_text(), re.M)
        self.assertGreaterEqual(len(faults), 12)
        for name, file, expression in faults:
            with self.subTest(name):
                path = ROOT / "core/bevm" / file
                done = subprocess.run(["sed", expression, path], text=True, capture_output=True, check=True)
                before, after = path.read_text().splitlines(), done.stdout.splitlines()
                self.assertEqual((len(after), sum(a != b for a, b in zip(before, after))), (len(before), 1))


@unittest.skipUnless(LIBRARIES and all(REAL.values()), "Set TX_DECODE, BEVM_TX, ETH_TRIE, NATIVE_PRECOMPILE and STATE_REFERENCE")
class Real(Folder):
    def commands(self, spoil=()):
        programs = {n: quote(Path(p).resolve()) for n, p in REAL.items()}
        bridge = quote("python3", "-B", ROOT / "adapters/precompile/bridge.py", "--engine", programs["BEVM_TX"] + " --native",
                       "--backend", programs["NATIVE_PRECOMPILE"])
        return {"bevm": quote(*spoil, PYTHON, "-B", ROOT / "adapters/state/blood.py", "--timeout", 60, "--decoder", programs["TX_DECODE"], "--engine", bridge),
                "revm": programs["STATE_REFERENCE"], "check-roots": programs["ETH_TRIE"], "roots": programs["ETH_TRIE"]}

    def test_execution_agrees_on_generated_transactions(self):
        done = self.start("run", self.commands(), self.temp / "out", "--cases", 400, "--seed", "test", "--shrink", 0, "--known", KNOWN)
        report = self.summary(done, 0)
        self.assertGreater(report["transactions"], 400)
        self.assertGreater(min(report["accepted"].values()), 10)

    def test_one_spoiled_reply_is_found(self):
        spoil = ["python3", "-B", ROOT / "adapters/state/corpus_fault.py", "gas", "test:1"]
        done = self.start("run", self.commands(spoil), self.temp / "out", "--cases", 20, "--seed", "test", "--shrink", 0, "--edges", 0, "--known", KNOWN)
        report = self.summary(done, 1)
        self.assertEqual((report["outcomes"]["differs"], report["firstDifference"]), ({"total": 1, "gasUsed": 1}, "test:1"))


if __name__ == "__main__":
    unittest.main()
