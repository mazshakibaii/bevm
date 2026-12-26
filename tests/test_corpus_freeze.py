"""Issue #29 seam: corpus_freeze freeze/check over a tiny synthetic archive, plus the real corpus when present.
Expected digests are computed here from literals, not with the adapter's functions."""
import contextlib
import copy
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "adapters/state"))
import corpus_freeze as corpus
# experiments/dvp has its own harness module, which test_dvp must be able to import in the same process.
sys.modules.pop("harness")

CORPUS = Path(os.environ.get("BEVM_CORPUS", Path.home() / "sprint/corpus29"))
A = "0x" + "11" * 20
PRE = {A: {"nonce": "0x00", "balance": "0x05", "code": "0x", "storage": {}}}
POST = {A: {"nonce": "0x01", "balance": "0x04", "code": "0x", "storage": {}}}
OK = {"hash": "0x" + "aa" * 32, "logs": "0x" + "bb" * 32, "txbytes": "0x01", "state": POST,
      "receipt": {"cumulativeGasUsed": "0x5208", "status": True, "logs": []}}
BAD = {"hash": "0x" + "cc" * 32, "logs": "0x" + "bb" * 32, "txbytes": "0x02", "state": PRE,
       "expectException": "TransactionException.NONCE_MISMATCH_TOO_LOW|TransactionException.OTHER_REASON"}
FILE = "state_tests/for_osaka/x/%s.json"


def case(*posts, chain="0x01", fork="Osaka"):
    return {"env": {"currentNumber": "0x01"}, "pre": PRE, "config": {"chainid": chain}, "post": {fork: list(posts)}}


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


class Freeze(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / "corpus"
        self.files = {FILE % "b": {"two": case(OK, BAD)}, FILE % "a": {"one": case(OK)}}
        self.index = [{"id": i, "fork": "Osaka", "format": "state_test", "pre_hash": None, "json_path": path,
                       "fixture_hash": "0x" + sha(c)} for path, cases in self.files.items() for i, c in cases.items()]

    def freeze(self, files=None, expected=2, fork="Osaka", places=None):
        path = self.dir / "fixtures.tar.gz"
        members = {".meta/index.json": {"test_count": len(self.index), "test_cases": self.index}, **(files or self.files)}
        # Without a fixed time, the same files give another archive hash a second later.
        with gzip.GzipFile(path, "wb", mtime=0) as packed, tarfile.open(fileobj=packed, mode="w") as tar:
            for name, value in members.items():
                raw = json.dumps(value).encode()
                info = tarfile.TarInfo("fixtures/" + name)
                info.size = len(raw)
                tar.addfile(info, io.BytesIO(raw))
        pin = {**corpus.parity.PIN, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
               "counts": {"state_test": len(self.index)}}
        with mock.patch.object(corpus.parity, "PIN", pin), contextlib.redirect_stdout(io.StringIO()):
            places = places or {fork: "."}
            made = corpus.freeze(path, self.out, places, dict.fromkeys(places, expected), sample=None)
        return made if len(places) > 1 else made[fork]

    def add(self, name, fork, folder, *posts):
        path = f"state_tests/for_{folder}/x/{name}.json"
        self.files[path] = {name: case(*posts, fork=fork)}
        self.index.append({**self.index[0], "id": name, "fork": fork, "json_path": path, "fixture_hash": "0x" + sha(self.files[path][name])})

    def refuses(self, message, **kw):
        with self.assertRaisesRegex(ValueError, message):
            self.freeze(**kw)
        self.assertFalse(self.out.exists())

    def test_one_line_per_variant_in_path_order(self):
        summary = self.freeze()
        given, want, rows = (lines(self.out / f"{n}.jsonl") for n in ("inputs", "oracle", "manifest"))
        self.assertEqual([(r["id"], r["variant"], r["variants"], r["expect"]) for r in rows],
                         [("one", 0, 1, "accepted"), ("two", 0, 2, "accepted"), ("two", 1, 2, "invalid")])
        self.assertEqual(given[2], {"id": rows[2]["caseId"], "fork": "Osaka", "env": {"currentNumber": "0x01"},
                                    "pre": PRE, "txbytes": "0x02"})
        self.assertEqual((want[0]["gasUsed"], want[0]["success"], want[0]["post"]), (21000, True, POST))
        self.assertEqual(want[2]["exception"], ["NONCE_MISMATCH_TOO_LOW", "OTHER_REASON"])
        for g, w, r in zip(given, want, rows):
            self.assertEqual((sha(g), sha(w)), (r["inputSha256"], r["oracleSha256"]))
        self.assertEqual(summary["totals"], {"fixtures": 2, "files": 2, "variants": 3, "accepted": 2, "invalid": 1,
                                             "unsupportedFixtures": 0, "unsupportedVariants": 0})
        for name, value in summary["sha256"].items():
            self.assertEqual(value, hashlib.sha256((self.out / name).read_bytes()).hexdigest())

    def test_another_fork_is_frozen_alone(self):
        self.add("three", "Amsterdam", "amsterdam", OK)
        summary = self.freeze(expected=1, fork="Amsterdam")
        self.assertEqual([(r["id"], r["fork"]) for r in lines(self.out / "manifest.jsonl")], [("three", "Amsterdam")])
        self.assertEqual([r["fork"] for r in lines(self.out / "inputs.jsonl")], ["Amsterdam"])
        self.assertEqual(summary["totals"]["fixtures"], 1)
        self.out = self.dir / "osaka"
        self.assertEqual(self.freeze()["totals"]["fixtures"], 2)

    def test_several_forks_in_one_read_equal_one_at_a_time(self):
        # A test that runs before a fork change sits in the transition's folder, under the earlier fork.
        self.add("three", "Cancun", "cancun", OK)
        self.add("four", "Cancun", "cancuntopragueattime15k", BAD)
        self.add("five", "Prague", "prague", OK)
        self.add("six", "Prague", "prague", OK)
        places = {"Cancun": "cancun", "Prague": "prague"}
        made = self.freeze(places=places)
        self.assertEqual([r["id"] for r in lines(self.out / "cancun/manifest.jsonl")], ["three", "four"])
        self.assertEqual({p.name for p in self.out.iterdir()}, {"cancun", "prague"})
        together, self.out = self.out, self.dir / "alone"
        self.assertEqual(self.freeze(fork="Cancun"), made["Cancun"])
        for path in self.out.iterdir():
            self.assertEqual(path.read_bytes(), (together / "cancun" / path.name).read_bytes(), path.name)
        self.out = self.dir / "stray"
        self.refuses("not in the index", places=places, files={**self.files, "state_tests/for_cancuntopragueattime15k/x/z.json": {}})

    def test_a_receipt_before_byzantium_has_a_root_instead_of_a_status(self):
        def old(root, **more):
            receipt = {k: v for k, v in OK["receipt"].items() if k != "status"}
            return {**OK, "receipt": {**receipt, "postState": root, **more}}
        self.add("three", "Frontier", "frontier", old(OK["hash"]))
        self.freeze(expected=1, fork="Frontier")
        self.assertEqual([(r["success"], r["gasUsed"]) for r in lines(self.out / "oracle.jsonl")], [(None, 21000)])
        for n, post in enumerate((old("0x" + "dd" * 32), old(OK["hash"], status=True), {**OK, "receipt": {"cumulativeGasUsed": "0x01", "logs": []}})):
            self.files.popitem(), self.index.pop()
            self.add("three", "Frontier", "frontier", post)
            self.out = self.dir / str(n)
            self.refuses("receipt", expected=1, fork="Frontier")

    def test_a_file_missing_from_the_index_is_refused_for_its_own_fork(self):
        stray = {**self.files, "state_tests/for_amsterdam/x/c.json": {}}
        self.freeze(files=stray)
        self.out = self.dir / "amsterdam"
        self.refuses("not in the index", files=stray, expected=0, fork="Amsterdam")

    def test_other_chain_is_recorded_and_stays_in_the_denominator(self):
        self.files[FILE % "a"]["one"] = case(OK, OK, chain="0x05")
        self.index[1]["fixture_hash"] = "0x" + sha(self.files[FILE % "a"]["one"])
        summary = self.freeze()
        self.assertEqual([(r["id"], r["variants"], r["reason"]) for r in summary["unsupported"]], [("one", 2, "chain id 5")])
        self.assertEqual((summary["totals"]["fixtures"], summary["totals"]["variants"],
                          summary["totals"]["unsupportedVariants"]), (2, 4, 2))
        self.assertEqual({r["id"] for r in lines(self.out / "manifest.jsonl")}, {"two"})

    def test_unsound_archives_are_refused_and_leave_nothing(self):
        changed = copy.deepcopy(self.files)
        changed[FILE % "a"]["one"]["env"]["currentNumber"] = "0x02"
        self.refuses("Fixture content differs: one", files=changed)
        self.refuses("Archive lacks", files={FILE % "a": self.files[FILE % "a"]})
        self.refuses("not in the index", files={**self.files, FILE % "c": {}})
        self.refuses("not in the index", files={**self.files, FILE % "a": {"one": case(OK), "extra": case(OK)}})
        self.refuses("2 Osaka fixtures, expected 14664", expected=14664)

    def test_existing_directory_is_kept(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            self.freeze()
        self.assertEqual(list(self.out.iterdir()), [])

    def test_check_finds_changed_corpus_and_wrong_roots(self):
        self.freeze()
        fake = self.dir / "roots.py"
        fake.write_text("import json,sys\nfor l in sys.stdin:\n r=json.loads(l)\n print(json.dumps({'id':r['id'],"
                        "'stateRoot':'0x'+('aa' if r['post']['%s']['nonce']=='0x01' else 'cc')*32,'logsHash':'0x'+'bb'*32}))\n" % A)
        command = f"{sys.executable} -B {fake}"
        self.assertEqual(corpus.check(self.out, command), 3)
        fake.write_text(fake.read_text().replace("'cc'", "'dd'"))
        with self.assertRaisesRegex(corpus.harness.Stop, "1 roots differ"):
            corpus.check(self.out, command)
        path = self.out / "inputs.jsonl"
        path.write_text(path.read_text().replace('"txbytes":"0x02"', '"txbytes":"0x03"'))
        with self.assertRaisesRegex(corpus.harness.Stop, "SHA-256"):
            corpus.check(self.out)


@unittest.skipUnless(CORPUS.is_dir(), "No frozen corpus")
class Frozen(unittest.TestCase):
    def test_whole_osaka_selection_and_the_sample(self):
        rows = {r["caseId"]: r for r in lines(CORPUS / "manifest.jsonl")}
        self.assertEqual((len(rows), len({r["key"] for r in rows.values()})), (14664, 14664))
        for row in lines(ROOT / "evidence/state-baseline/manifest.jsonl"):
            self.assertEqual(rows[row["caseId"]], row)


if __name__ == "__main__":
    unittest.main()
