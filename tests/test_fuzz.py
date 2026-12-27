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
import textwrap
import unittest

from tests.test_tx import LIBRARIES, PYTHON

ROOT = Path(__file__).resolve().parents[1]
FUZZ = ROOT / "adapters/fuzz/fuzz.py"
REAL = {n: os.environ.get(n) for n in ("TX_DECODE", "BEVM_TX", "ETH_TRIE", "NATIVE_PRECOMPILE", "STATE_REFERENCE")}
SENDER = "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"
# Disagreements with REVM that evidence/engine-fuzz/report.md explains: which fault of several is named, EIP-7610, an account 3 that a
# failed transaction touched, and EIP-8037's gas limit.
KNOWN = "refusal: |account with only storage: |empty account 3: |gas limit over 32 bits: "
# Accepts everything and changes nothing. The mode says which cases go wrong, and how. An account without code whose storage is not
# empty stands for a creation at its address: one gas more says that it was refused. Every engine does so if the account has a nonce.
ENGINE = """
import json, sys, time
mode, word = sys.argv[1:]
for line in sys.stdin:
    row = json.loads(line)
    codes = [bytes.fromhex(x["code"][2:]) for x in row["pre"].values()]
    reply = {"id": row["id"], "status": "accepted", "output": "0x", "gasUsed": 21000, "success": True, "logs": [], "post": row["pre"]}
    if mode == "gas-alone":
        codes = [code for code in codes if len(code) == 1]
    if mode.startswith("gas") and any(bytes.fromhex(word) in code for code in codes):
        reply["gasUsed"] += 1
    bare = [x for x in row["pre"].values() if x["storage"] and x["code"] == "0x"]
    if any(x["nonce"] != "0x00" or mode in ("lone", "lone-and-more", "lone-everywhere") for x in bare):
        reply["gasUsed"] += 1
    if mode == "lone-and-more" and any(x["nonce"] == "0x00" for x in bare):
        reply["logs"] = [{"address": "0x" + "00" * 20, "topics": [], "data": "0x"}]
    if mode == "lone-everywhere":
        reply["output"] = "0x01"
    if mode in ("third", "third-and-more", "gone"):
        third = "0x" + "3".zfill(40)
        reply["success"] = False
        if mode != "gone":
            reply["post"] = {**row["pre"], third: {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}}}
        else:
            reply["post"] = {a: x for a, x in row["pre"].items() if a != third}
        reply["gasUsed"] += mode == "third-and-more"
    if mode == "slow" and row["id"] == word:
        time.sleep(2)
    if mode == "limit":
        reply = {"id": row["id"], "status": "unsupported", "reason": word}
    if mode == "mostly" and row["id"][-1] != "0":
        reply = {"id": row["id"], "status": "error", "reason": word}
    if mode == "status" and row["id"].endswith("7"):
        reply = {"id": row["id"], "status": word.split(":")[0], "reason": word.split(":")[1]}
    if mode == "crash" and row["id"].endswith(word):
        sys.exit("engine: " + line)
    if mode == "gas-until-osaka" and row["fork"] == "Osaka":
        reply = {"id": row["id"], "status": "unsupported", "reason": "Osaka"}
    if mode == "drop" and row["id"] == word:
        continue
    print(json.dumps(reply))
"""
ROOTS = """
import json, sys
for line in sys.stdin:
    reply = json.dumps({"id": json.loads(line)["id"], "stateRoot": "0x" + sys.argv[1][-2:] * 32, "logsHash": "0x" + "00" * 32})
    print(reply)
    if sys.argv[1] == "twice-00" and json.loads(line)["id"].endswith(":60"):
        print(reply)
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

    def commands(self, mode="same", word="", root="00", revm="same", geth=None, judge=None):
        """An engine other than BEVM is a mode, or a mode and its word."""
        python = [sys.executable, "-B"]
        engine = lambda *words: quote(*python, self.temp / "engine", *words)
        others = {name: engine(*([x, "limit"] if isinstance(x, str) else x)) for name, x in (("revm", revm), ("geth", geth), ("judge", judge)) if x}
        return {"bevm": engine(mode, word), **others,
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
        # This one refuses to create at such an account, and does nothing else wrong.
        known = self.fuzz(0, "--known", KNOWN, mode="lone")["outcomes"]["known"]
        self.assertEqual(known, {"total": known["total"], "account with only storage: gasUsed": known["total"]})

    def test_a_known_cause_does_not_hide_a_second_difference_in_the_same_transaction(self):
        lone = self.fuzz(0, "--known", KNOWN, mode="lone")["outcomes"]["known"]["total"]
        # A log too many, only in the transactions with such an account. Then one byte of output too many, in all of them.
        for mode, detail, count in (("lone-and-more", "gasUsed logs", lone), ("lone-everywhere", "gasUsed output", lone)):
            with self.subTest(mode):
                shutil.rmtree(self.temp / "out")
                outcomes = self.fuzz(1, "--known", KNOWN, "--shrink", 0, mode=mode)["outcomes"]
                self.assertNotIn("known", outcomes)
                self.assertEqual(outcomes["differs"][detail], count)
        shutil.rmtree(self.temp / "out")
        outcomes = self.fuzz(1, "--known", KNOWN, "--shrink", 0, "--fork", "Berlin", mode="third-and-more", revm="gone")["outcomes"]
        self.assertEqual(outcomes, {"differs": {"total": 40, "gasUsed post": 40}})

    def test_a_gas_limit_over_32_bits_is_known_if_the_rest_of_the_transaction_agrees(self):
        lines = self.script("""
import fuzz
class Engines:
    name = "revm"
    def one(self, case): return asked.append(case["tx"]["gasLimit"]) or (outcome,)
for fork, limit, outcome in (("Amsterdam", 1 << 32, "agrees"), ("Amsterdam", 1 << 32, "differs"), ("Amsterdam", 1 << 25, "agrees"), ("Osaka", 1 << 32, "agrees")):
    asked = []
    text = fuzz.cause(Engines(), {"fork": fork, "tx": {"gasLimit": limit}}, "bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, revm accepted",
                      {"status": "invalid"}, {"status": "accepted"})
    print(text.split(": ")[0], asked)""")
        plain = "bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, revm accepted"
        self.assertEqual(lines, ["gas limit over 32 bits [4294967295]", f"{plain} [4294967295]", f"{plain} []", f"{plain} []"])

    def test_two_names_for_a_refusal_are_known_if_the_specification_has_bevms(self):
        # The third argument is what the specification says. The last two rows have a nonce of 65 bits and of 64.
        lines = self.script("""
import types
import fuzz
def cause(name, bevm, eels, tx={}, asked="eels"):
    engines = fuzz.Engines(types.SimpleNamespace(eels=asked), name)
    engines.ask = lambda command, rows: {"a": {"id": "a", "status": "invalid", "reason": eels}}
    fuzz.generate.row = lambda case: case
    return fuzz.cause(engines, {"id": "a", "tx": tx}, "refusal: x", {"status": "invalid", "reason": bevm}, None)
print(cause("geth", "NONCE_IS_MAX", "NONCE_IS_MAX"))
print(cause("revm", "NONCE_IS_MAX", "SENDER_NOT_EOA"))
print(cause("revm", "NONCE_IS_MAX", "no such name"))
print(cause("revm", "NONCE_IS_MAX", "NONCE_IS_MAX", asked=None))
print(cause("eels", "TransactionException.NONCE_OVERFLOW", "SENDER_NOT_EOA", {"nonce": 1 << 64}))
print(cause("eels", "TransactionException.NONCE_OVERFLOW", "SENDER_NOT_EOA", {"nonce": (1 << 64) - 1}))""")
        self.assertEqual(lines, ["named like the specification: refusal: x", "refusal: x", "no name in the specification: refusal: x", "refusal: x",
                                 "integer too wide: refusal: x", "refusal: x"])

    def test_geth_is_compared_and_counted_on_its_own(self):
        # Geth alone differs, so its counts have the difference and REVM's have none.
        report = self.fuzz(1, "--keep", 1, "--shrink", 0, geth="lone-everywhere")
        self.assertEqual(report["outcomes"], {"agrees": {"total": 40, "success": 40}})
        self.assertEqual(report["geth"]["differs"]["total"], 40)
        saved = self.files()
        self.assertEqual({(x["engine"], x["geth"]["output"], x["bevm"]["output"]) for x in saved.values()}, {("geth", "0x01", "0x")})
        paths = [self.temp / "out" / name for name in saved]
        self.assertEqual(self.start("replay", self.commands(), *paths).returncode, 0)
        self.assertEqual(self.start("replay", self.commands(geth="lone-everywhere"), *paths).returncode, 1)

    def night(self, code, *switches, **mode):
        done = self.start("night", self.commands(**mode), self.temp / "out", "--seed", "a night", "--edges", 0, *switches)
        self.assertEqual(done.returncode, code, done.stdout[-3000:] + done.stderr[-3000:])
        path = self.temp / "out/night.json"
        return json.loads(path.read_text()) if path.exists() else done.stderr

    def test_a_night_records_its_commit_and_its_range_on_every_fork(self):
        report = self.night(0, "--seconds", 300, "--cases", 3, geth="same")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()
        self.assertEqual((report["commit"], report["seed"], report["new"]), (head, "a night", []))
        self.assertEqual(len(report["forks"]), 15)
        for fork, found in report["forks"].items():
            self.assertEqual((found["fork"], found["start"], found["generated"]), (fork, 0, 3))
            self.assertEqual(found["geth"], {"agrees": {"total": 3, "success": 3}})
            self.assertEqual(json.loads((self.temp / f"out/{fork}.json").read_text()), found)

    def test_a_night_ends_after_the_first_batch_of_each_fork_when_its_time_is_up(self):
        report = self.night(0, "--seconds", 0.001, "--cases", 120)
        self.assertEqual({x["generated"] for x in report["forks"].values()}, {50})

    def test_a_night_reports_each_kind_of_difference_once(self):
        # LOG4 in any account's code costs this engine one gas more, on every fork.
        report = self.night(1, "--seconds", 300, "--cases", 30, "--shrink", 60, mode="gas", word="a4", geth="same", judge="same")
        # The two other engines and the specification agree, so this is one bug of BEVM and not three.
        (new,) = report["new"]
        self.assertEqual((new["engines"][:2], new["difference"], len(new["forks"])), (["revm", "geth"], "gasUsed", 15))
        for engine in ("outcomes", "geth"):
            self.assertEqual(new["transactions"], sum(x[engine]["differs"]["total"] for x in report["forks"].values()))
        small = json.loads((self.temp / "out" / new["file"]).read_text())
        self.assertEqual([x["code"] for x in small["case"]["pre"].values()], ["0xa4"])
        self.assertEqual((small["ours"], small["eelsAgreesWith"]), (True, ["revm", "geth"]))

    def everything(self, done):
        """All that a run of the workflow would show: its log, and the names and texts of its files."""
        return done.stdout + done.stderr + "".join(p.name + p.read_text() for p in (self.temp / "out").iterdir())

    def test_a_night_shows_nothing_of_a_difference_that_may_be_another_projects_bug(self):
        wrong, right = ("gas", "a4"), "same"
        for name, engines in {
            "the specification sides with BEVM": {"geth": wrong, "judge": right},
            "it sides with nobody": {"geth": wrong, "judge": "lone-everywhere"},
            "it gives no answer": {"geth": ("status", "invalid:NONCE_IS_MAX"), "judge": ("status", "unsupported:why")},
            "it crashes": {"geth": ("status", "invalid:NONCE_IS_MAX"), "judge": ("crash", "7")},
            "Geth shares BEVM's mistake": {"mode": "gas", "word": "a4", "geth": wrong, "judge": right},
            "Geth crashes": {"geth": ("crash", "7"), "judge": right},
            "nobody is asked": {"geth": wrong},
        }.items():
            with self.subTest(name):
                done = self.start("night", self.commands(**engines), self.temp / "out", "--seed", "a night", "--seconds", 300, "--cases", 20,
                                  "--shrink", 5)
                self.assertEqual(done.returncode, 1, done.stderr)
                text = self.everything(done)
                self.assertNotRegex(text, r"a night:\d|gasUsed|differs|broken|crash|txbytes")
                night = json.loads((self.temp / "out/night.json").read_text())
                self.assertEqual(night["new"], [])
                # Any count next to the range would show that something is missing, and on which fork.
                for fork, report in night["forks"].items():
                    self.assertEqual(report, {"commit": night["commit"], "seed": "a night", "fork": fork, "generated": 20})
                    self.assertEqual(json.loads((self.temp / f"out/{fork}.json").read_text()), report)
                self.assertEqual({p.name for p in (self.temp / "out").iterdir()}, {f"{f}.json" for f in night["forks"]} | {"night.json", "look-privately.json"})
                shutil.rmtree(self.temp / "out")

    def test_a_night_that_fails_after_it_hid_something_says_only_that(self):
        for name, engines in {
            "Geth breaks on most cases": {"geth": ("mostly", "why"), "judge": "same"},
            "a program fails in a later batch": {"geth": ("gas", "a4"), "judge": "same", "root": "twice-00"},
        }.items():
            with self.subTest(name):
                done = self.start("night", self.commands(**engines), self.temp / "out", "--seed", "a night", "--seconds", 300, "--cases", 70, "--edges", 0)
                self.assertEqual((done.returncode, done.stdout, done.stderr),
                                 (2, "", "ERROR Stop The night failed, and before that it hid a difference. See adapters/fuzz/README.md#a-private-look\n"))
                self.assertTrue((self.temp / "out/look-privately.json").exists())
                self.assertNotRegex(self.everything(done), r"a night:\d|gasUsed|outcomes|transactions")
                shutil.rmtree(self.temp / "out")

    def test_a_night_that_fails_does_not_print_the_text_of_the_error(self):
        # The root program's answer comes twice for case 60, and the harness names it.
        text = self.night(2, "--seconds", 300, "--cases", 70, root="twice-00")
        self.assertIn("Frontier: Stop. Its text may hold a case", text)
        self.assertNotIn("a night:60", text)

    def judge(self, bevm, revm, geth, eels, engine="revm"):
        """Is it BEVM's bug? Each reply is a status and a reason."""
        lines = self.script(f"""
import types
import fuzz
replies = {{name: {{"id": "a", "status": x[0], "reason": x[1], "success": True, "gasUsed": 1, "output": "0x", "logs": [], "post": {{}}}}
           for name, x in zip(("bevm", "revm", "geth", "eels"), {(bevm, revm, geth, eels)})}}
args = types.SimpleNamespace(eels="eels", revm="revm", geth="geth")
print(fuzz.judged(args, {{"input": {{"id": "a"}}, "engine": {engine!r}, "bevm": replies["bevm"], {engine!r}: replies[{engine!r}]}}, replies)["ours"])""")
        return lines == ["True"]

    def test_an_engine_without_a_verdict_is_not_taken_for_right(self):
        accepted, refused = ("accepted", ""), ("invalid", "NONCE_IS_MAX")
        self.assertTrue(self.judge(accepted, refused, refused, refused))
        self.assertFalse(self.judge(accepted, refused, ("unsupported", "why"), refused))

    def test_the_specification_must_agree_with_the_engine_that_differs(self):
        # Geth has the specification's reason and REVM has words that no table knows. REVM's difference isn't confirmed, and Geth's is.
        replies = ("accepted", ""), ("invalid", "no such name"), ("invalid", "NONCE_IS_MAX"), ("invalid", "NONCE_IS_MAX")
        self.assertFalse(self.judge(*replies, engine="revm"))
        self.assertTrue(self.judge(*replies, engine="geth"))

    def test_a_case_has_the_same_follow_up_whatever_ran_before_it(self):
        lines = self.script("""
import json, types
import fuzz
asked = {}
def execute(command, rows, timeout):
    asked.update({r["id"]: r["txbytes"] for r in rows if r["id"].endswith(":gas")})
    return "ok", "".join(json.dumps({"id": r["id"], "status": "accepted", "output": "0x", "gasUsed": 30000, "success": True, "logs": [], "post": {}}) + "\\n" for r in rows)
fuzz.execute, fuzz.hashes = execute, lambda command, rows, timeout: {r["id"]: "00" for r in rows}
args = types.SimpleNamespace(bevm="b", revm="r", geth=None, eels=None, coverage=None, roots="r", check_roots="c", timeout=9, limit=float("inf"), end=None,
                             start=0, seed="s", fork="Osaka", faults=0, known=None, public=False, judge_every=50, edges=0.5)
found = []
for ranges in ([(0, 60)], [(0, 7), (7, 60)]):
    asked.clear()
    for first, last in ranges:
        fuzz.batch((args, first, last))
    found.append(dict(asked))
print(len(found[0]) > 10, found[0] == found[1])""")
        self.assertEqual(lines, ["True True"])

    def test_a_bug_of_bevm_shows_next_to_a_hidden_one_with_the_same_fields(self):
        # LOG4 costs BEVM one gas more and LOG3 costs Geth one more. Only cases without LOG3 may show.
        report = self.night(1, "--seconds", 300, "--cases", 30, "--shrink", 20, mode="gas", word="a4", geth=("gas", "a3"), judge="same")
        (new,) = report["new"]
        self.assertEqual(new["difference"], "gasUsed")
        saved = [json.loads(p.read_text()) for p in (self.temp / "out").glob("*-gasUsed-*.json")]
        self.assertGreater(len(saved), 1)
        for item in saved:
            codes = [bytes.fromhex(x["code"][2:]) for x in item["input"]["pre"].values()]
            self.assertEqual((item["ours"], any(b"\xa4" in c for c in codes), any(b"\xa3" in c for c in codes)), (True, True, False))
        self.assertTrue((self.temp / "out/look-privately.json").exists())

    def test_a_smaller_case_that_may_be_another_projects_bug_is_not_shown(self):
        # LOG4 costs BEVM one gas more, and so it does Geth if the code is nothing else. The smallest case would show Geth's bug.
        report = self.night(1, "--seconds", 300, "--cases", 30, "--shrink", 60, mode="gas", word="a4", geth=("gas-alone", "a4"), judge="same")
        small = json.loads((self.temp / "out" / report["new"][0]["file"]).read_text())
        codes = [x["code"] for x in small["input"]["pre"].values()]
        self.assertTrue(small["ours"] and any("a4" in x for x in codes) and "0xa4" not in codes, codes)
        self.assertLess(sum(map(len, codes)), 40)

    def test_a_night_can_be_repeated_with_everything_that_it_hid(self):
        engines = {"geth": ("gas", "a4"), "judge": "same"}
        first = self.night(1, "--seconds", 300, "--cases", 20, **engines)
        done = self.start("night", self.commands(**engines), self.temp / "again", "--again", self.temp / "out", "--edges", 0, "--shrink", 20)
        self.assertEqual(done.returncode, 1, done.stderr)
        again = json.loads(done.stdout)
        self.assertEqual({f: x["generated"] for f, x in again["forks"].items()}, {f: x["generated"] for f, x in first["forks"].items()})
        (new,) = again["new"]
        self.assertEqual((again["seed"], new["engines"], new["difference"], new["ours"]), ("a night", ["geth"], "gasUsed", False))
        self.assertEqual([x["code"] for x in json.loads((self.temp / "again" / new["file"]).read_text())["case"]["pre"].values()], ["0xa4"])
        # On another commit the engine may be another one.
        for path in (self.temp / "out").glob("[A-Z]*.json"):
            path.write_text(json.dumps({**json.loads(path.read_text()), "commit": "c0ffee"}))
        done = self.start("night", self.commands(**engines), self.temp / "third", "--again", self.temp / "out")
        self.assertEqual((done.returncode, "c0ffee" in done.stderr), (2, True))

    def test_a_night_that_fails_later_keeps_the_cases_it_had(self):
        self.night(2, "--seconds", 300, "--cases", 30, mode="gas-until-osaka", word="a4", judge="same")
        saved = [json.loads(p.read_text()) for p in (self.temp / "out").glob("*-gasUsed-*.json")]
        self.assertIn("Frontier", {x["case"]["fork"] for x in saved})
        self.assertFalse((self.temp / "out/night.json").exists())

    def clocked(self, execute, *switches):
        """A night on a clock that only the engines move, by `execute(command, rows, timeout)`. (exit code, seconds)"""
        lines = self.script(f"""
import contextlib, io, json, sys, types
import fuzz
clock = [0.0]
fuzz.time = types.SimpleNamespace(monotonic=lambda: clock[0])
def late(timeout):
    clock[0] += timeout
    return "timeout", f"no result within {{timeout}} s"
def on_time(rows, seconds, gas=lambda row: 1):
    clock[0] += seconds
    return "ok", "".join(json.dumps({{"id": r["id"], "status": "accepted", "output": "0x", "gasUsed": gas(r), "success": True, "logs": [], "post": r["pre"]}}) + "\\n" for r in rows)
def has(row, code):
    return any(code in x["code"] for x in row["pre"].values())
{textwrap.dedent(execute)}
fuzz.execute, fuzz.hashes = execute, lambda command, rows, timeout: {{r["id"]: "00" for r in rows}}
fuzz.Pool = lambda jobs: contextlib.nullcontext(types.SimpleNamespace(imap=map))
sys.argv = ["fuzz.py", "night", "--bevm", "bevm", "--revm", "revm", "--judge", "eels", "--roots", "r", "--check-roots", "c", {str(self.temp / "out")!r},
            "--seed", "h", *{list(map(str, switches))}]
with contextlib.redirect_stdout(io.StringIO()):
    code = fuzz.main()
print(code, clock[0])""")
        return tuple(map(float, lines[0].split()))

    def test_an_engine_that_never_ends_leaves_a_night_its_time(self):
        # The workflow's own numbers. BEVM never ends on a case with LOG4 and a JUMPDEST after it.
        seconds, shrink = re.search(r"--seconds (\d+) --shrink (\d+)", (ROOT / ".github/workflows/generated.yml").read_text()).groups()
        limit = re.search(r"night \]\] \|\| timeouts=\(\d+ \d+ (\d+)\)", (ROOT / "adapters/fuzz/run.sh").read_text())[1]
        code, clock = self.clocked("""
            def execute(command, rows, timeout):
                return late(timeout) if command == "bevm" and any(has(r, "a45b") for r in rows) else on_time(rows, 0.1 * len(rows))
            """, "--timeout", limit, "--seconds", seconds, "--shrink", shrink, "--cases", 100)
        night = json.loads((self.temp / "out/night.json").read_text())
        # A quarter more than the time to compare, as without the hang, and a minute for what was under way.
        self.assertLess(clock, int(seconds) * 1.25 + 60)
        self.assertEqual((code, [x["difference"] for x in night["new"]]), (1, ["bevm broken: timeout: no result in time"]))
        # The cases that do end were compared, on every fork.
        self.assertTrue(all(x["outcomes"]["agrees"]["total"] > 20 for x in night["forks"].values()))
        # Every variant of a case that never ends could take its whole time too.
        self.assertEqual(list((self.temp / "out").glob("*-small.json")), [])

    def test_the_specification_has_time_to_answer_when_a_fork_ends(self):
        # LOG4 costs BEVM one gas more. The specification needs 15 seconds for a question, on a loaded machine.
        code, _ = self.clocked("""
            def execute(command, rows, timeout):
                seconds = 15 if command == "eels" else 1.5
                return late(timeout) if timeout < seconds else on_time(rows, seconds, lambda row: 1 + (command == "bevm" and has(row, "a4")))
            """, "--timeout", 120, "--seconds", 900, "--shrink", 0, "--cases", 2000)
        self.assertEqual((code, (self.temp / "out/look-privately.json").exists()), (1, False))

    def test_a_program_that_had_only_a_moment_is_not_late(self):
        lines = self.script("""
import types
import fuzz
clock, fuzz.time = [0.0], types.SimpleNamespace(monotonic=lambda: clock[0])
def execute(command, rows, timeout):
    clock[0] += timeout
    return "timeout", ""
fuzz.execute = execute
for left in (30, 40, 400):
    for rows in ([{"id": "a"}], [{"id": "a"}, {"id": "b"}]):
        print(left, *(r["status"] for r in fuzz.answers("x", rows, 120, clock[0] + left).values()))
print(*(r["status"] for r in fuzz.answers("x", [{"id": "a"}], 120, clock[0] + 9).values()))""")
        self.assertEqual(lines, ["30 broken", "30 cut cut", "40 broken", "40 broken broken", "400 broken", "400 broken broken", "cut"])

    def test_a_small_sample_of_the_specification_does_not_fail_a_night(self):
        # One case of each fork is in the sample, and the specification gives no answer.
        report = self.night(0, "--seconds", 300, "--cases", 1, judge="limit")
        self.assertEqual(report["forks"]["Osaka"]["eelsSample"]["unsupported"]["total"], 1)

    def test_no_known_cause_excuses_a_difference_from_the_specification(self):
        lines = self.script("""
import types
import fuzz
three, empty = "0x" + "3".zfill(40), {"nonce": "0x00", "balance": "0x00", "code": "0x", "storage": {}}
gone = {"id": "a", "status": "accepted", "output": "0x", "gasUsed": 1, "success": False, "logs": [], "post": {}}
for name in ("revm", "eels"):
    engines = fuzz.Engines(types.SimpleNamespace(eels="eels"), name)
    engines.one = lambda case: ("agrees",)
    print(fuzz.cause(engines, {"fork": "Berlin", "tx": {}, "pre": {}}, "post", {**gone, "post": {three: empty}}, gone))
    print(fuzz.cause(engines, {"fork": "Amsterdam", "tx": {"gasLimit": 1 << 32}}, f"bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, {name} accepted",
                     {"status": "invalid"}, {"status": "accepted"}).split(": ")[0])""")
        self.assertEqual(lines, ["empty account 3: post", "gas limit over 32 bits", "post", "bevm invalid GAS_LIMIT_EXCEEDS_MAXIMUM, eels accepted"])

    def test_a_night_without_a_comparison_has_failed(self):
        for fakes in ({"revm": "limit"}, {"geth": "limit"}, {"mode": "crash", "word": "a night:0", "judge": "same"}):
            with self.subTest(fakes):
                self.assertIn("were compared", self.night(2, "--seconds", 300, "--cases", 1, **fakes))
                shutil.rmtree(self.temp / "out")

    def test_a_late_batch_runs_case_by_case_with_more_time(self):
        report = self.fuzz(0, "--timeout", 1, mode="slow", word="1:3")
        self.assertEqual(report["outcomes"], {"agrees": {"total": 40, "success": 40}})

    def test_a_seed_with_a_colon_still_asks_the_judge(self):
        judge = self.commands()["revm"]
        report = self.fuzz(0, "--seed", "a:b", "--judge", judge, "--judge-every", 20, "--edges", 1)
        # Cases 0 and 20, and each again with another gas limit.
        self.assertEqual((report["transactions"], report["eelsSample"]), (80, {"agrees": {"total": 4, "success": 4}}))

    def test_a_difference_in_the_sample_of_the_specification_is_saved(self):
        # Cases 0 and 20 of 40.
        report = self.fuzz(1, "--judge", self.commands(revm="lone-everywhere")["revm"], "--judge-every", 20, "--shrink", 0)
        self.assertEqual((report["outcomes"], report["eelsSample"]["differs"]["total"]), ({"agrees": {"total": 40, "success": 40}}, 2))
        self.assertEqual({x["engine"] for x in self.files().values()}, {"eels"})

    def test_a_difference_from_an_empty_account_3_has_its_own_name(self):
        known = self.fuzz(0, "--fork", "Berlin", "--known", KNOWN, mode="third", revm="gone")["outcomes"]["known"]
        self.assertEqual(known, {"total": 40, "empty account 3: post": 40})

    def test_intrinsic_gas(self):
        # 21000 + 16 * 2 + 4, a creation's 32000 + 2, an address with two slots, and a tuple. The floor is 10 a token.
        lines = self.script("""
import generate as g
print(g.intrinsic({"to": "0x", "data": "0x11ff00"}), g.intrinsic({"to": "0x11", "data": "0x", "accessList": [["", ["", ""]]], "authorizationList": [0]}))""")
        self.assertEqual(lines, ["(53038, 21090) (52200, 21000)"])

    def test_intrinsic_gas_on_amsterdam(self):
        # A creation: 12000 + 12000, two bytes at 16 and one at 4, and 2 for a word. The floor is 24000 + 3 * 64.
        # A call with ETH: 12000 + 9000, 2900 + 2 * 2000 for the list, 64 for each of its 84 bytes, and 7816 for a tuple.
        # The sender to itself: 12000.
        lines = self.script("""
import generate as g
own = g.hexed(g.address(1))
for tx in ({"to": "0x", "data": "0x11ff00"}, {"to": "0x11", "value": 1, "data": "0x", "accessList": [["", ["", ""]]], "authorizationList": [0]},
           {"to": own, "value": 1, "data": "0x"}):
    print(g.intrinsic({"key": 1, "value": 0, **tx}, "Amsterdam"))""")
        self.assertEqual(lines, ["(24038, 24192)", f"({21000 + 6900 + 5376 + 7816}, {21000 + 5376})", "(12000, 12000)"])

    def test_depth_of_an_eip_8024_operand(self):
        # The EIP's examples: DUPN 0x80 is 17 and 0x00 is 145, EXCHANGE 0x8e is (1, 2) and 0x8f is (1, 29). 0x5b is refused.
        lines = self.script("""
import generate as g
print(*(g.deepest("DUPN", b) for b in (0x80, 0, 0x5b)), *(g.deepest("EXCHANGE", b) for b in (0x8e, 0x8f, 0x5b)))""")
        self.assertEqual(lines, ["17 145 0 2 29 0"])

    def test_a_fork_shapes_its_cases(self):
        # A reserve for state gas is a gas limit over 2^24. A slot number of nine bytes would not fit.
        lines = self.script("""
import generate as g
for fork in ("Osaka", "Amsterdam"):
    cases = [g.make("fork", n, fork) for n in range(150)]
    print(fork, any(c["tx"]["gasLimit"] > 1 << 25 for c in cases), {("slotNumber" in c["env"]) for c in cases},
          max(int(c["env"].get("slotNumber", "0x0"), 16) for c in cases).bit_length() in range(33, 65))""")
        self.assertEqual(lines, ["Osaka False {False} False", "Amsterdam True {True} True"])

    def test_every_case_can_have_faults(self):
        report = self.fuzz(1, "--faults", 2, "--shrink", 0, mode="status", word="invalid:NONCE_IS_MAX")
        self.assertEqual(report["faults"], 2)
        cases = [saved["case"] for saved in self.files().values()]
        lines = self.script("""
import generate as g, json
print(json.dumps([g.make("1", n, "Osaka", 2) for n in (7, 17, 27)]))
print(sum(g.make("1", n) == g.make("1", n, "Osaka", 2) for n in range(40)))""")
        self.assertCountEqual(cases, json.loads(lines[0]))
        self.assertEqual(lines[1], "0")

    def test_no_fault_takes_a_number_below_zero(self):
        # A transaction to its own sender costs 12000 on Amsterdam, and a fault may ask for 21000 less.
        lines = self.script("""
import random
import generate as g
own, least = g.hexed(g.address(1)), []
for n in range(50):
    tx = {"type": 0, "key": 1, "chainId": 1, "protected": True, "nonce": 0, "gasPrice": 0, "gasLimit": 12000, "to": own, "value": 0, "data": "0x"}
    case, sender = {"id": "a", "fork": "Amsterdam", "env": {}, "pre": {}, "tx": tx}, {}
    for fault in (g.fault_gas_low, g.fault_block_gas, g.fault_funds):
        fault(random.Random(n), case, sender)
    g.row(case)
    least.append((tx["gasLimit"], case["env"]["currentGasLimit"], sender["balance"]))
print(min(least))""")
        self.assertEqual(lines, ["(0, '0x00', '0x00')"])

    def test_an_older_fork_has_only_what_had_arrived(self):
        # What is compiled and not only listed. The names and numbers are those of the EIPs in each fork.
        lines = self.script("""
import generate as g
later = "DELEGATECALL STATICCALL REVERT RETURNDATASIZE SHL CREATE2 EXTCODEHASH CHAINID SELFBALANCE BASEFEE PUSH0 TLOAD MCOPY BLOBHASH CLZ".split()
used, op = set(), g.Code.op
def watched(self, name, *rest):
    at = len(self.bytes)
    op(self, name, *rest)
    used.add(self.bytes[at])
g.Code.op = watched
for fork in ("Frontier", "Byzantium", "Berlin", "Prague"):
    used.clear()
    cases = [g.make("old", n, fork) for n in range(150)]
    print(fork, [n for n in later if g.OP[n] in used], len(used) > 80, {c["tx"]["type"] for c in cases}, len(g.FORKS[fork]["precompiles"]),
          sorted(k[7:] for k in cases[0]["env"] if k[7:] in ("BaseFee", "Random", "ExcessBlobGas")), any(c["tx"].get("fault") == "high-s" for c in cases))""")
        early = ["DELEGATECALL", "STATICCALL", "REVERT", "RETURNDATASIZE"]
        berlin = early + ["SHL", "CREATE2", "EXTCODEHASH", "CHAINID", "SELFBALANCE"]
        self.assertEqual(lines, ["Frontier [] True {0} 4 [] True", f"Byzantium {early} True {{0}} 8 [] False", f"Berlin {berlin} True {{0, 1}} 9 [] False",
                                 f"Prague {berlin + ['BASEFEE', 'PUSH0', 'TLOAD', 'MCOPY', 'BLOBHASH']} True {{0, 1, 2, 3, 4}} 17 "
                                 "['BaseFee', 'ExcessBlobGas', 'Random'] False"])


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
        for fork in ("Frontier", "Berlin", "Osaka", "Amsterdam"):
            with self.subTest(fork):
                done = self.start("run", self.commands(), self.temp / fork, "--fork", fork, "--cases", 400, "--seed", "test", "--shrink", 0, "--known", KNOWN)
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
