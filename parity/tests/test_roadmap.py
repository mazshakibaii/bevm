import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import bench
import settlement_model as dvp


class Roadmap(unittest.TestCase):
    def test_scope(self):
        plan = json.loads((bench.DATA/"roadmap.json").read_text())
        self.assertEqual(sum(s["days"] for s in plan["spikes"]), 10)
        self.assertEqual([s["id"] for s in plan["gates"]], [f"G{i}" for i in range(9)])
        self.assertTrue(all(g["status"] == "open" for g in plan["gates"]))
        self.assertEqual(len(plan["controls"]), 6)
        self.assertEqual(len(bench.rows("wide")), 8)

    def test_correctness_before_speed(self):
        case = bench.rows("tiny")[0]
        self.assertNotIn("expected", bench.request(case, 3, 1))
        obj = dict(case["expected"], id=case["id"], iterations=3, elapsedNs=30, consistent=True)
        self.assertEqual(bench.validate(obj, case, 3), 10)
        for k, v in [("id","wrong"),("output","0x"),("gasLeft",False),("status","revert"),
                     ("iterations",2),("elapsedNs",0),("consistent",False)]:
            with self.assertRaises(ValueError):
                bench.validate({**obj, k:v}, case, 3)

    def test_paired_screen(self):
        c = bench.rows("tiny")[0]
        a = dict(c["expected"], id=c["id"], iterations=5, elapsedNs=60000000, consistent=True)
        b = dict(a, elapsedNs=120000000)
        raw = [dict(pair=i, case=c["id"], order="AB" if i%2==0 else "BA", A=a,B=b) for i in range(30)]
        out = bench.analyse(raw,[c],30,5,"AB")["cases"][c["id"]]
        self.assertEqual(out["bootstrap95"],[0.5,0.5])
        self.assertEqual(bench.analyse(raw,[c],30,5,"AA")["cases"][c["id"]]["assessment"],"noisy")
        with self.assertRaises(ValueError):
            bench.analyse(raw[:-1],[c],30,5,"AB")
        with self.assertRaises(ValueError):
            bench.analyse(raw[::-1],[c],30,5,"AB")

    def test_run_and_fault(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            env=bench.ROOT/"evidence"/"run.template.json"
            with self.assertRaises(ValueError):
                bench.meta(env)
            (p/"meta").write_text(env.read_text().replace("<supply>", "synthetic"))
            for f in ("a","b"):
                (p/f).write_text(f)
            args=SimpleNamespace(pairs=2,iterations=8,warmup=1,meta=p/"meta",aa=False,bevm=p/"a",
                                 revm=p/"b",out=p/"out",profile="tiny")
            expected={c["id"]:c["expected"] for c in bench.rows("tiny")}
            def fake(path,req):
                return dict(expected[req["id"]],id=req["id"],iterations=8,elapsedNs=12,consistent=True)
            with patch.object(bench,"sample",side_effect=fake), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(bench.run(args),1)
                self.assertEqual(len((args.out/"raw.jsonl").read_text().splitlines()),6)
                with self.assertRaises(FileExistsError):
                    bench.run(args)
            args.out=p/"invalid"
            with patch.object(bench,"sample",return_value={}), self.assertRaises(ValueError):
                bench.run(args)
            self.assertFalse((args.out/"summary.json").exists())

    def test_lost_reply_and_conflicts(self):
        s=dvp.State()
        a=dvp.Intent("a")
        t,status=dvp.apply(s,0,a,fault="after")
        self.assertEqual(status,"reply-lost")
        self.assertEqual(dvp.apply(t,0,a),(t,"duplicate"))
        self.assertEqual(dvp.apply(t,0,dvp.Intent("a",1)),(t,"id-conflict"))
        self.assertEqual(dvp.apply(t,0,dvp.Intent("b")),(t,"stale"))
        self.assertEqual(dvp.apply(s,0,a,fault="between"),(s,"aborted"))
        self.assertEqual(dvp.apply(s,0,a,now=20),(s,"unauthorised"))
        self.assertEqual(dvp.explore(),10000)
