"""Harness checks only. No Blood runtime or Ethereum node required."""
import collections
import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import parity


class Harness(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.man = self.root / "manifest"
        self.out = self.root / "results"
        self.index = {"test_count":2,"test_cases":[
            {"id":"case-A","format":"state_test","fork":"Osaka",
             "json_path":"state_tests/a.json","fixture_hash":"0x"+"ab"*32},
            {"id":"case-B","format":"transaction_test","fork":"Prague",
             "json_path":"transaction_tests/b.json","fixture_hash":"0x"+"cd"*32}]}
        self.count = {"state_test":1,"transaction_test":1}
        self.buf = io.StringIO()
        self.stream = contextlib.redirect_stdout(self.buf)
        self.stream.__enter__()
        self.addCleanup(self.stream.__exit__, None, None, None)

    def test_packaged_inventory(self):
        load = lambda f: json.loads((parity.DATA / (f+".json")).read_text())
        self.assertEqual(sum(parity.PIN["counts"].values()), 357032)
        self.assertEqual(len(set(load("sources")["paths"])),2203)
        ops = load("opcodes")
        self.assertEqual([int(i["byte"],16) for i in ops], list(range(256)))
        self.assertEqual(sum(i["dispatch"] for i in ops),149)
        self.assertEqual(len(set(i["address"] for i in load("precompiles"))),18)
        ids = [i["id"] for i in load("backlog")["tasks"]]
        self.assertEqual(len(set(ids)),len(ids))
        self.assertEqual(len(ids),105)
        self.assertEqual(sum(i[0] in "PVJCTBHNQ" for i in ids),79)
        cases = list(parity.readlines(parity.DATA / "smoke.jsonl"))
        self.assertEqual(len(set(r["id"] for r in cases)),235)
        bad = {r["code"] for r in cases if r["id"].startswith("invalid-")}
        self.assertEqual(bad, {i["byte"] for i in ops if not i["dispatch"]})

    def test_archive_and_selection(self):
        b = json.dumps(self.index).encode()
        archive = self.root / "fixtures.tar.gz"
        with tarfile.open(archive,"w:gz") as f:
            record = tarfile.TarInfo("fixtures/.meta/index.json")
            record.size = len(b)
            f.addfile(record, io.BytesIO(b))
        pin = dict(bytes=archive.stat().st_size,sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),counts=self.count)
        with patch.object(parity,"PIN",pin):
            args = parity.argparse.Namespace(archive=archive, fork=["Osaka"],format=["state_test"],match=None,out=self.man)
            parity.select(args)
            rows = list(parity.readlines(self.man))
            self.assertEqual([r["id"] for r in rows],["case-A"])
            args.match = "missing"
            with self.assertRaises(ValueError): parity.select(args)
            pin["sha256"]="wrong"
            with self.assertRaises(ValueError): parity.verify_archive(archive,pin)

    def test_missing_duplicate_extra_and_failures(self):
        rows = parity.prepare(self.index,self.count)
        dump = lambda l: "".join(json.dumps(v)+"\n" for v in l)
        self.man.write_text(dump(rows))
        results = [{"key":r["key"],"status":"pass"} for r in rows]
        def run(l):
            self.out.write_text(dump(l))
            return parity.score(self.man,self.out)
        self.assertEqual(run(results),0)
        self.assertEqual(run(results[:1]),1)
        for status in parity.STATUSES[1:]:
            self.assertEqual(run([results[0],dict(results[1],status=status)]),1)
        for bad in [results[0],dict(key="extra",status="pass"),dict(results[1],status="typo")]:
            with self.assertRaises(ValueError): run([results[0],bad])

    def test_invalid_index(self):
        with self.assertRaises(ValueError): parity.prepare(self.index,{"state_test":2})
        entry=self.index["test_cases"][0]
        self.index["test_cases"]=[entry,entry]
        with self.assertRaises(ValueError): parity.prepare(self.index,{"state_test":2})

    def test_adapter_protocol(self):
        # A mock emitter tests transport only. It is never used for VM validation.
        sample = [{"id":"A","expected":{"status":"success","gasLeft":0,"output":"0x"}}]
        with patch.object(parity,"readlines",return_value=sample):
            def run(output):
                return parity.smoke([sys.executable,"-c",f"print({json.dumps(output)!r})"],5)
            good={"id":"A",**sample[0]["expected"]}
            self.assertEqual(run(good),0)
            self.assertEqual(run(dict(good,gasLeft=1)),1)
            self.assertEqual(run(dict(good,gasLeft=False)),1)
            with self.assertRaises(ValueError): run(dict(good,id="B"))


if __name__ == "__main__":
    unittest.main()
