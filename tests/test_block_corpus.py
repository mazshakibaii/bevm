"""Issue #118 seam: adapters/block freezes block tests from a tiny synthetic archive and scores fake engines on them.
Every expected value is a literal here. The one digest rule, of an id, is written out again."""
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BLOCK = ROOT / "adapters/block"
sys.path.insert(0, str(BLOCK))
import freeze
# test_corpus_freeze imports these itself, and takes harness out again for the other harness module of test_dvp.
for name in ("harness", "extract", "corpus_freeze"):
    sys.modules.pop(name, None)

A, B = "0x" + "11" * 20, "0x" + "22" * 20
PRE = {A: {"nonce": "0x00", "balance": "0x05", "code": "0x", "storage": {}}}
POST = {A: {"nonce": "0x01", "balance": "0x04", "code": "0x", "storage": {"0x01": "0x02"}},
        B: {"nonce": "0x00", "balance": "0x01", "code": "0x", "storage": {}}}
GENESIS, ONE, TWO = ("0x" + d * 32 for d in ("aa", "bb", "cc"))
BLOBS = {"BPO2": {"target": "0x0e", "max": "0x15", "baseFeeUpdateFraction": "0xb24b3f"},
         "Osaka": {"target": "0x06", "max": "0x09", "baseFeeUpdateFraction": "0x4c6964"},
         "Amsterdam": {"target": "0x0f", "max": "0x16", "baseFeeUpdateFraction": "0xb24b40"},
         "AmsterdamBPODecrease": {"target": "0x09", "max": "0x0e", "baseFeeUpdateFraction": "0x729e16"}}
OSAKA = {"target": 6, "max": 9, "fraction": 5007716}
CHANGE = "BPO2ToAmsterdamAtTime15k"


def good(rlp, parent, own, time="0x0c"):
    return {"rlp": rlp, "blockHeader": {"parentHash": parent, "hash": own, "timestamp": time}, "blocknumber": "1", "transactions": []}


def bad(rlp, *names, time="0x0c", decoded=True):
    shown = {"rlp_decoded": {"blockHeader": {"timestamp": time}}} if decoded else {}
    return {"rlp": rlp, "expectException": "|".join(names), **shown}


def case(network, head, *blocks, post=POST):
    # A block of a header with three fields and two empty lists.
    return {"network": network, "config": {"network": network, "chainid": "0x01", "blobSchedule": BLOBS}, "pre": PRE, "postState": post,
            "genesisRLP": "0xc6c3010203c0c0", "genesisBlockHeader": {"hash": GENESIS}, "lastblockhash": head, "blocks": list(blocks)}


# Leading zeros go, and zero is an empty string.
LIST = [{"address": A, "nonceChanges": [{"blockAccessIndex": "0x02", "postNonce": "0x01"}],
         "balanceChanges": [{"blockAccessIndex": "0x01", "postBalance": "0x00"}], "codeChanges": [{"blockAccessIndex": "0x01", "newCode": "0xef01"}],
         "storageChanges": [{"slot": "0x0c", "slotChanges": [{"blockAccessIndex": "0x01", "postValue": "0x0100"}]}], "storageReads": ["0x00", "0x0080"]}]
LIST_RLP = "0xf1f094" + "11" * 20 + "c8c70cc5c401820100" + "c3808180" + "c3c20180" + "c3c20201" + "c5c40182ef01"

GAS, FUNDS, LIMIT = "TransactionException.INTRINSIC_GAS_TOO_LOW", "TransactionException.INSUFFICIENT_ACCOUNT_FUNDS", "BlockException.INVALID_GASLIMIT"
CASES = {
    "valid": case("Osaka", ONE, good("0x01", GENESIS, ONE)),
    "refused": case("Osaka", GENESIS, bad("0x02", GAS, FUNDS, decoded=False), post=PRE),
    # The third block builds on the first, because the second is refused.
    "mixed": case("Osaka", TWO, good("0x03", GENESIS, ONE), bad("0x04", LIMIT), good("0x05", ONE, TWO)),
    "change": case(CHANGE, TWO, good("0x06", GENESIS, ONE, "0x3a97"), {**good("0x07", ONE, TWO, "0x3a98"), "blockAccessList": LIST}),
}
NETWORKS = {"Osaka": (3, 5), CHANGE: (1, 2)}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def number(name):
    return sha(name.encode())[:16]


def lines(path):
    return {r["id"]: r for r in map(json.loads, path.read_text().splitlines())}


class Corpus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / "corpus"

    def freeze(self, cases=CASES, networks=NETWORKS, stray=None, index=None):
        old = {"older": case("London", ONE, good("0x08", GENESIS, ONE))}
        files, rows = {}, []
        for name, value in {**cases, **old}.items():
            path = f"blockchain_tests/for_{value['network'].lower()}/x/{name}.json"
            files[path] = {name: {**value, "_info": {"comment": "left out of the hash"}}}
            digest = "0x" + sha(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
            rows.append({"id": name, "fork": value["network"], "format": "blockchain_test", "json_path": path, "fixture_hash": digest})
        rows = index(rows) if index else rows
        path = self.dir / "fixtures.tar.gz"
        with gzip.GzipFile(path, "wb", mtime=0) as packed, tarfile.open(fileobj=packed, mode="w") as tar:
            for name, value in {".meta/index.json": {"test_count": len(rows), "test_cases": rows}, **files, **(stray or {})}.items():
                raw = json.dumps(value).encode()
                info = tarfile.TarInfo("fixtures/" + name)
                info.size = len(raw)
                tar.addfile(info, io.BytesIO(raw))
        pin = {"bytes": path.stat().st_size, "sha256": sha(path.read_bytes()), "counts": {"blockchain_test": len(rows)}}
        with mock.patch.object(freeze.parity, "PIN", pin):
            return freeze.freeze(path, self.out, networks)


class Freeze(Corpus):
    def refuses(self, message, **kw):
        with self.assertRaisesRegex(ValueError, message):
            self.freeze(**kw)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["fixtures.tar.gz"])

    def test_inputs_hold_what_an_engine_may_see_and_no_more(self):
        self.freeze()
        given = lines(self.out / "Osaka/inputs.jsonl")
        self.assertEqual(set(given), {number(n) for n in ("valid", "refused", "mixed")})
        self.assertEqual(given[number("mixed")], {
            "id": number("mixed"), "chainId": 1, "genesis": "0xc3010203", "pre": PRE,
            "blocks": [{"rlp": rlp, "accessList": None, "fork": "Osaka", "blob": OSAKA} for rlp in ("0x03", "0x04", "0x05")]})
        self.assertEqual(given[number("refused")]["blocks"], [{"rlp": "0x02", "accessList": None, "fork": "Osaka", "blob": OSAKA}])

    def test_answers_name_every_allowed_reason(self):
        self.freeze()
        want = lines(self.out / "Osaka/answers.jsonl")
        self.assertEqual(want[number("mixed")], {
            "id": number("mixed"), "test": "mixed", "path": "blockchain_tests/for_osaka/x/mixed.json",
            "blocks": [None, ["INVALID_GASLIMIT"], None], "head": TWO, "post": POST})
        self.assertEqual((want[number("refused")]["blocks"], want[number("refused")]["head"], want[number("refused")]["post"]),
                         ([["INTRINSIC_GAS_TOO_LOW", "INSUFFICIENT_ACCOUNT_FUNDS"]], GENESIS, PRE))

    def test_the_summary_counts_and_pins_each_network(self):
        summary = self.freeze()
        self.assertEqual((summary["tests"], summary["blocks"]), (4, 7))
        found = {n: (s["tests"], s["blocks"], s["invalidBlocks"]) for n, s in summary["networks"].items()}
        self.assertEqual(found, {"Osaka": (3, 5, 2), CHANGE: (1, 2, 0)})
        self.assertEqual({p.name for p in self.out.iterdir()}, {"Osaka", CHANGE, "summary.json"})
        for network, one in summary["networks"].items():
            for name, digest in one["sha256"].items():
                self.assertEqual(digest, sha((self.out / network / name).read_bytes()))
        self.assertEqual(json.loads((self.out / "summary.json").read_text()), summary)

    def test_a_block_takes_the_rules_of_its_time(self):
        self.freeze()
        [given] = lines(self.out / CHANGE / "inputs.jsonl").values()
        self.assertEqual([(b["fork"], b["blob"]) for b in given["blocks"]],
                         [("Osaka", {"target": 14, "max": 21, "fraction": 11684671}),
                          ("Amsterdam", {"target": 15, "max": 22, "fraction": 11684672})])
        for network, time, want in (("Paris", 0, ("Paris", "Paris")), ("BPO1", 0, ("Osaka", "BPO1")),
                                    ("AmsterdamBPOIncrease", 0, ("Amsterdam", "AmsterdamBPOIncrease")),
                                    ("ParisToShanghaiAtTime15k", 14999, ("Paris", "Paris")),
                                    ("ParisToShanghaiAtTime15k", 15000, ("Shanghai", "Shanghai")),
                                    ("BPO1ToBPO2AtTime15k", 15000, ("Osaka", "BPO2")),
                                    ("AmsterdamToBPODecreaseAtTime15k", 14999, ("Amsterdam", "Amsterdam")),
                                    ("AmsterdamToBPODecreaseAtTime15k", 15000, ("Amsterdam", "AmsterdamBPODecrease"))):
            self.assertEqual(freeze.rules(network, time), want, (network, time))

    def test_the_access_list_beside_a_block_is_an_input(self):
        refused = bad("0x09", LIMIT)
        refused["rlp_decoded"]["blockAccessList"] = [*LIST, *LIST]
        self.freeze({**CASES, "list": case("Amsterdam", GENESIS, refused, post=PRE)}, {**NETWORKS, "Amsterdam": (1, 1)})
        [given] = lines(self.out / CHANGE / "inputs.jsonl").values()
        self.assertEqual([b["accessList"] for b in given["blocks"]], [None, LIST_RLP])
        # Twice the account is 98 bytes, in the order of the test. The list then has a longer head.
        [given] = lines(self.out / "Amsterdam/inputs.jsonl").values()
        self.assertEqual([b["accessList"] for b in given["blocks"]], ["0xf862" + 2 * LIST_RLP[4:]])

    def test_before_cancun_there_are_no_blob_parameters(self):
        old = case("Paris", ONE, good("0x01", GENESIS, ONE))
        del old["config"]["blobSchedule"]
        self.freeze({"old": old}, {"Paris": (1, 1)})
        self.assertIsNone(lines(self.out / "Paris/inputs.jsonl")[number("old")]["blocks"][0]["blob"])

    def test_the_header_is_cut_out_of_a_long_block(self):
        header = "f838" + "01" * 56
        self.assertEqual(freeze.header("0xf83c" + header + "c0c0"), "0x" + header)

    def test_a_block_whose_fork_cannot_be_told_stops_the_freeze(self):
        lost = case(CHANGE, GENESIS, bad("0x02", GAS, decoded=False), post=PRE)
        self.refuses("no time", cases={"lost": lost}, networks={CHANGE: (1, 1)})

    def test_unsound_tests_and_archives_are_refused_and_leave_nothing(self):
        one = {"Osaka": (1, 1)}
        self.refuses("parent", cases={"x": case("Osaka", TWO, good("0x01", ONE, TWO))}, networks=one)
        self.refuses("last valid block", cases={"x": case("Osaka", TWO, good("0x01", GENESIS, ONE))}, networks=one)
        self.refuses("changed the state", cases={"x": case("Osaka", GENESIS, bad("0x01", GAS))}, networks=one)
        self.refuses("Unknown reason", cases={"x": case("Osaka", GENESIS, bad("0x01", "GAS"), post=PRE)}, networks=one)
        self.refuses("expected", networks={**NETWORKS, "Osaka": (3, 6)})
        self.refuses("expected", networks={**NETWORKS, "Prague": (1, 1)})
        self.refuses("not in the index", stray={"blockchain_tests/for_osaka/x/z.json": {}})
        self.refuses("Archive lacks", index=lambda rows: [*rows, {**rows[0], "json_path": "blockchain_tests/for_osaka/x/y.json"}])
        self.refuses("content differs", index=lambda rows: [{**r, "fixture_hash": "0x00"} for r in rows])

    def test_an_existing_folder_is_kept(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.freeze()
        self.assertEqual(list(self.out.iterdir()), [])


class Score(Corpus):
    def setUp(self):
        super().setUp()
        self.freeze()
        self.index, self.pins = self.dir / "index.json", self.out / "summary.json"
        subprocess.run([sys.executable, "-B", BLOCK / "fake.py", "index", self.out, self.index], check=True)

    def score(self, engine, *extra):
        """Return the exit code and the class of each test that didn't pass, by name."""
        out = self.dir / "results.json"
        out.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, "-B", BLOCK / "score.py", self.out, "--pins", self.pins, "--engine", engine,
                               "--out", out, "--jobs", "2", *extra], capture_output=True, text=True, timeout=60)
        self.err, self.report = done.stderr, json.loads(out.read_text()) if out.exists() else None
        if self.report:
            self.assertEqual(sum(self.report["status"].values()), self.report["selected"]["tests"])
        return done.returncode, {r["test"]: r["class"] for r in self.report["failures"]} if self.report else None

    def fake(self, *kind):
        return " ".join(map(str, (sys.executable, "-B", BLOCK / "fake.py", *kind[:1], self.index, *kind[1:])))

    def own(self, body):
        """An engine written here. It has the inputs in rows and the right replies in replies."""
        path = self.dir / "own.py"
        path.write_text("import json, os, sys, time\nrows = [json.loads(l) for l in sys.stdin]\n"
                        f"NAMES = {({number(n): n for n in CASES})!r}\n"
                        f"def ok(n): return {{'id': n, 'blocks': [{{'status': 'accepted'}}], 'head': {ONE!r}, 'post': {POST!r}}}\n" + body)
        return f"{sys.executable} -B {path}"

    def test_the_right_answers_pass(self):
        self.assertEqual(self.score(self.fake("right")), (0, {}), self.err)
        self.assertEqual((self.report["selected"], self.report["status"]), ({"tests": 4, "blocks": 7}, {"pass": 4}))
        self.assertEqual(self.report["networks"], {"Osaka": {"pass": 3}, CHANGE: {"pass": 1}})

    def test_engines_that_are_wrong_everywhere_get_the_score_worked_out_beforehand(self):
        # Two of the four tests have no invalid block, and one has nothing else.
        self.assertEqual(self.score(self.fake("accept")), (1, {"refused": "accepted-invalid", "mixed": "accepted-invalid"}))
        self.assertEqual(self.score(self.fake("refuse")), (1, {n: "rejected-valid" for n in ("valid", "mixed", "change")}))
        self.assertEqual(self.score(self.fake("reason")), (1, {"refused": "wrong-exception", "mixed": "wrong-exception"}))
        self.assertEqual(self.score(self.fake("unsupported")), (1, dict.fromkeys(CASES, "unsupported")))
        self.assertEqual(self.report["status"], {"unsupported": 4})

    def test_one_planted_fault_costs_exactly_that_test(self):
        for kind, failure in (("account", "post"), ("slot", "post"), ("reason", "wrong-exception"), ("head", "head"),
                              ("unsupported", "unsupported"), ("missing", "missing"), ("crash", "engine-crash")):
            with self.subTest(kind=kind):
                self.assertEqual(self.score(self.fake(kind, number("mixed"))), (1, {"mixed": failure}), self.err)

    def test_a_wrong_state_is_shown_by_what_differs(self):
        self.score(self.fake("slot", number("mixed")))
        [row] = self.report["failures"]
        self.assertEqual((row["actual"], row["expected"]), ({A: {"storage": {"0x01": "0x03"}}}, {A: {"storage": {"0x01": "0x02"}}}))
        self.assertEqual((row["id"], row["network"], row["status"]), (number("mixed"), "Osaka", "fail"))

    def only(self, change):
        return self.score(self.own(f"reply = ok(rows[0]['id'])\n{change}\nprint(json.dumps(reply))"), "--id", "valid")

    def test_other_spellings_of_the_same_state_pass(self):
        self.assertEqual(self.only("a = reply['post'][%r]\na['nonce'] = '0x1'\na['storage'] = {'0x1': '0x0002', '0x5': '0x0'}" % A), (0, {}), self.err)

    def test_a_missing_or_extra_account_is_found(self):
        self.assertEqual(self.only(f"del reply['post'][{B!r}]"), (1, {"valid": "post"}))
        self.assertEqual((self.report["failures"][0]["actual"], self.report["failures"][0]["expected"]), ({B: None}, {B: POST[B]}))
        self.assertEqual(self.only(f"reply['post']['0x' + '33' * 20] = reply['post'][{B!r}]"), (1, {"valid": "post"}))

    def test_a_malformed_reply_is_an_error(self):
        for change in ("reply['blocks'] = []", "reply['blocks'] *= 2", "reply['blocks'][0]['status'] = 'maybe'", "reply['blocks'] = None",
                       "reply['blocks'] = [None]", "reply['blocks'][0]['name'] = 'X'", "reply['blocks'] = [{'status': 'invalid'}]",
                       "reply['blocks'] = [{'status': 'invalid', 'name': ''}]", "del reply['head']", "reply['head'] = '0x01'",
                       "del reply['post']", "reply['post'] = []", "reply['more'] = 1",
                       "reply['blocks'] = [{'status': 'unsupported', 'reason': ''}]"):
            with self.subTest(change=change):
                self.assertEqual(self.only(change), (1, {"valid": "malformed"}), self.err)

    def test_an_unsupported_block_needs_no_state(self):
        self.assertEqual(self.only("reply = {'id': reply['id'], 'blocks': [{'status': 'unsupported', 'reason': 'x'}]}"), (1, {"valid": "unsupported"}))

    def test_an_error_before_an_unsupported_block_is_still_a_failure(self):
        engine = self.own("print(json.dumps({'id': rows[0]['id'], 'blocks': [{'status': 'invalid', 'name': 'X'}] + [{'status': 'unsupported', 'reason': 'x'}] * 2}))")
        self.assertEqual(self.score(engine, "--id", "mixed"), (1, {"mixed": "rejected-valid"}))

    def test_a_wrong_reason_does_not_hide_an_unsupported_block(self):
        engine = self.own("print(json.dumps({'id': rows[0]['id'], 'blocks': [{'status': 'accepted'}, {'status': 'invalid', 'name': 'X'}, {'status': 'unsupported', 'reason': 'x'}]}))")
        self.assertEqual(self.score(engine, "--id", "mixed"), (1, {"mixed": "unsupported"}))

    def test_a_wrong_reason_hides_no_other_fault(self):
        """So a refused block that is known to get another name must still leave the state alone."""
        for change, failure in (("", "wrong-exception"), ("reply['head'] = reply['head'][:-1] + '1'", "head"),
                                (f"reply['post'][{A!r}]['balance'] = '0x06'", "post"), ("reply['blocks'] = [{'status': 'accepted'}]", "accepted-invalid")):
            engine = self.own(f"reply = {{'id': rows[0]['id'], 'blocks': [{{'status': 'invalid', 'name': 'X'}}], 'head': {GENESIS!r}, 'post': {PRE!r}}}\n"
                              f"{change}\nprint(json.dumps(reply))")
            with self.subTest(failure):
                self.assertEqual(self.score(engine, "--id", "refused"), (1, {"refused": failure}), self.err)

    def test_a_bad_batch_is_split_until_the_guilty_test_stands_alone(self):
        reply = "for r in rows:\n    if NAMES[r['id']] == 'valid': print(json.dumps(ok(r['id'])))"
        for fault, failure in (("os._exit(3)", "engine-crash"), ("time.sleep(60)", "engine-timeout"), ("print('noise')", "unattributable")):
            engine = self.own(f"if any(NAMES[r['id']] == 'mixed' for r in rows): {fault}\n{reply}")
            self.assertEqual(self.score(engine, "--id", "valid", "--id", "mixed", "--timeout", "3"), (1, {"mixed": failure}), self.err)
            self.assertEqual(self.report["faults"][0]["guilty"], [number("mixed")])

    def test_a_fault_that_does_not_recur_is_not_a_pass(self):
        flag = self.dir / "flag"
        engine = self.own(f"if len(rows) == 2 and not os.path.exists({str(flag)!r}): open({str(flag)!r}, 'w'); os._exit(3)\n"
                          "for r in rows:\n    print(json.dumps(ok(r['id']) if NAMES[r['id']] == 'valid' else"
                          f" {{'id': r['id'], 'blocks': [{{'status': 'invalid', 'name': 'INTRINSIC_GAS_TOO_LOW'}}], 'head': {GENESIS!r}, 'post': {PRE!r}}}))")
        self.assertEqual(self.score(engine, "--id", "valid", "--id", "refused"), (1, {}), self.err)
        self.assertEqual(self.report["status"], {"pass": 2})

    def test_selection_by_network_and_id(self):
        self.assertEqual(self.score(self.fake("accept"), "--network", CHANGE), (0, {}))
        self.assertEqual(self.report["selected"], {"tests": 1, "blocks": 2})
        self.assertEqual(self.score(self.fake("accept"), "--id", "valid", "--id", number("mixed")), (1, {"mixed": "accepted-invalid"}))
        self.assertEqual(self.report["selected"], {"tests": 2, "blocks": 4})
        for extra in (("--network", "Prague"), ("--id", "nothing"), ("--network", CHANGE, "--id", "valid")):
            self.assertEqual(self.score(self.fake("right"), *extra), (2, None))

    def test_a_changed_corpus_is_not_scored(self):
        path = self.out / "Osaka/inputs.jsonl"
        whole = path.read_text()
        path.write_text(whole.replace('"rlp":"0x02"', '"rlp":"0x03"'))
        self.assertEqual(self.score(self.fake("right")), (2, None))
        self.assertIn("inputs.jsonl", self.err)
        self.assertEqual(self.score(self.fake("right"), "--network", CHANGE), (0, {}))
        path.write_text(whole)
        summary = json.loads(self.pins.read_text())
        summary["networks"]["Osaka"]["tests"] = 4
        self.pins.write_text(json.dumps(summary))
        self.assertEqual(self.score(self.fake("right")), (2, None))

    def test_a_program_that_cannot_start_stops_the_run(self):
        self.assertEqual(self.score("/no/such/program"), (2, None))


if __name__ == "__main__":
    unittest.main()
