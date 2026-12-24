"""S05 checks at three seams: the batch adapter wire contract, the kit's paired runner and the verdict on its output.

Offline, canned adapters drive the real runner and the committed evidence is re-analysed. Set BEVM_BENCH and REVM_BENCH
(experiments/bench/build.sh does) to also run the executables. Expected frame results are literals.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/S05"
sys.path.insert(0, str(ROOT / "experiments/bench"))
import verdict

ENGINES = {"bevm": os.environ.get("BEVM_BENCH"), "revm": os.environ.get("REVM_BENCH")}
WORD = "0x" + "00" * 31 + "2a"
CASES = {
    "exact-42": ("0x602a5f5260205ff3", 16, "success", 0, WORD),
    "short-42": ("0x602a5f5260205ff3", 15, "exception", 0, "0x"),
    "revert-42": ("0x602a5f5260205ffd", 10000, "revert", 9984, WORD),
}
CANNED = """#!{python}
import json, sys
cases = {cases!r}
x = json.loads(sys.stdin.read())
_, _, status, left, output = cases[x["id"]]
row = dict(id=x["id"], status=status, gasLeft=left, output=output, consistent=True, iterations=x["iterations"],
           elapsedNs=60_000_000)
if x["id"] == "revert-42":
    row.update({change!r})
print(json.dumps(row))
"""


def meta(path):
    fields = json.loads((ROOT / "parity/evidence/run.template.json").read_text())
    path.write_text(json.dumps({k: "synthetic" if "<" in v else v for k, v in fields.items()}))
    return path


def canned(path, **change):
    path.write_text(CANNED.format(python=sys.executable, cases=CASES, change=change))
    path.chmod(0o755)
    return path


def kit(out, *engines, pairs=2):
    return subprocess.run([sys.executable, "-B", str(ROOT / "parity/tools/bench.py"), *map(str, engines), "--meta",
                           str(meta(out.parent / "meta.json")), "--iterations", "1000", "--pairs", str(pairs),
                           "--out", str(out)], text=True, capture_output=True)


class Runner(unittest.TestCase):
    def test_a_wrong_result_aborts_the_comparison(self):
        faults = {"gasLeft": 9983, "status": "success", "output": "0x", "consistent": False, "iterations": 999}
        for field, value in faults.items():
            for side in ("bevm", "revm"):
                with self.subTest(field=field, side=side), tempfile.TemporaryDirectory() as temp:
                    temp = Path(temp)
                    exes = {name: canned(temp / name, **({field: value} if name == side else {"note": name}))
                            for name in ("bevm", "revm")}
                    done = kit(temp / "out", "--bevm", exes["bevm"], "--revm", exes["revm"])
                    self.assertEqual(done.returncode, 1, done.stderr)
                    self.assertIn("No valid comparison", done.stderr)
                    self.assertFalse((temp / "out/summary.json").exists())
                    self.assertTrue((temp / "out/raw.jsonl").read_text())


class Verdict(unittest.TestCase):
    """Synthetic paired runs. REVM takes 60 ms a batch and BEVM 90 ms."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.aa, self.ab = self.run_dir("aa", 60_000_000), self.run_dir("ab", 90_000_000)

    def run_dir(self, mode, a_ns):
        out = self.temp / mode
        out.mkdir()
        rows = []
        for i in range(30):
            for j, (name, (_, _, status, left, output)) in enumerate(CASES.items()):
                side = dict(id=name, status=status, gasLeft=left, output=output, consistent=True, iterations=1000)
                rows.append({"pair": i, "case": name, "order": "AB" if (i + j) % 2 == 0 else "BA",
                             "A": {**side, "elapsedNs": a_ns}, "B": {**side, "elapsedNs": 60_000_000}})
        hashes = {"A": "r" if mode == "aa" else "b", "B": "r"}
        (out / "run.json").write_text(json.dumps(dict(mode=mode.upper(), cases=list(CASES), hashes=hashes, pairs=30,
                                                      iterations=1000, warmup=10, environment={"cpu": "synthetic"})))
        self.write(out, rows)
        return out

    def rows(self, out):
        return [json.loads(line) for line in (out / "raw.jsonl").read_text().splitlines()]

    def write(self, out, rows):
        (out / "raw.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))

    def refused(self, reason):
        result = verdict.classify(self.aa, self.ab)
        self.assertEqual({case["verdict"] for case in result["cases"].values()}, {"inconclusive"})
        self.assertIn(reason, " ".join(result["reasons"]))
        for case in result["cases"].values():
            self.assertNotIn("overhead", case)

    def test_clean_runs_report_each_case(self):
        result = verdict.classify(self.aa, self.ab)
        self.assertEqual(result["reasons"], [])
        self.assertEqual(set(result["cases"]), set(CASES))
        for case in result["cases"].values():
            self.assertEqual((case["verdict"], case["overhead"]), ("screen-only", 0.5))

    def test_noisy_control(self):
        rows = self.rows(self.aa)
        for row in rows:
            if row["case"] == "short-42":
                row["A"]["elapsedNs"] = 66_000_000
        self.write(self.aa, rows)
        self.refused("AA short-42 is noisy")

    def test_short_batch(self):
        rows = self.rows(self.ab)
        rows[4]["B"]["elapsedNs"] = 49_999_999
        self.write(self.ab, rows)
        self.refused("AB short-42 is recalibrate")

    def test_missing_pair(self):
        self.write(self.ab, self.rows(self.ab)[:-1])
        self.refused("Missing or extra pairs")

    def test_missing_run(self):
        (self.aa / "raw.jsonl").unlink()
        self.refused("AA")

    def test_divergent_result(self):
        rows = self.rows(self.ab)
        rows[2]["A"]["gasLeft"] = 9983
        self.write(self.ab, rows)
        self.refused("revert-42 mismatch in gasLeft")

    def test_control_from_another_setup(self):
        clean = json.loads((self.aa / "run.json").read_text())
        changes = {"iterations": (2000, "mismatch in iterations"), "warmup": (11, "different warmup"),
                   "environment": ({}, "different environment"), "hashes": ({"A": "x", "B": "x"}, "different revm")}
        for key, (value, reason) in changes.items():
            with self.subTest(key=key):
                (self.aa / "run.json").write_text(json.dumps({**clean, key: value}))
                self.refused(reason)


@unittest.skipUnless(all(ENGINES.values()), "set BEVM_BENCH and REVM_BENCH")
class Contract(unittest.TestCase):
    def send(self, engine, *args, **change):
        code, gas, *_ = CASES["exact-42"]
        packet = {"id": "exact-42", "fork": "Osaka", "code": code, "gas": gas, "iterations": 1000, "warmup": 10, **change}
        packet = {k: v for k, v in packet.items() if v is not None}
        return subprocess.run([engine, *args], input=json.dumps(packet) + "\n", text=True, capture_output=True)

    def test_responses(self):
        for name, engine in ENGINES.items():
            for case, (code, gas, status, left, output) in CASES.items():
                with self.subTest(engine=name, case=case):
                    done = self.send(engine, id=case, code=code, gas=gas)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    got = json.loads(done.stdout)
                    self.assertGreater(got.pop("elapsedNs"), 0)
                    self.assertEqual(got, dict(id=case, status=status, gasLeft=left, output=output, consistent=True,
                                               iterations=1000))

    def test_refusals_have_no_result(self):
        bad = [{"iterations": 0}, {"iterations": None}, {"warmup": 0}, {"fork": "Paris"}, {"code": "602a"},
               {"expected": {"gasLeft": 0}}, {"gas": -1}, {"code": "0x5f54"}]
        for name, engine in ENGINES.items():
            for change in bad:
                with self.subTest(engine=name, change=change):
                    done = self.send(engine, **change)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertEqual(done.stdout, "")

    def test_time_grows_with_the_count(self):
        # Work removed by the optimiser would not scale. The bounds are wide because this is not a measurement.
        for name, engine in ENGINES.items():
            with self.subTest(engine=name):
                small, large = [min(json.loads(self.send(engine, iterations=n, warmup=10_000).stdout)["elapsedNs"]
                                    for _ in range(5)) for n in (100_000, 1_000_000)]
                self.assertGreater(large / small, 5)
                self.assertLess(large / small, 20)
                self.assertGreater(large / 1_000_000, 5, "under 5 ns cannot be a fresh frame")

    def test_the_check_is_cheap_for_every_case(self):
        # glibc's AVX-512 memcmp took 200 ns on Rust's empty output. See evidence/S05/empty-check.log.
        for name, engine in ENGINES.items():
            for case, (code, gas, *_) in CASES.items():
                with self.subTest(engine=name, case=case):
                    runs = [json.loads(self.send(engine, "--control", code=code, gas=gas, iterations=100_000).stdout)
                            for _ in range(3)]
                    self.assertEqual({(r["control"], r["iterations"], r["consistent"]) for r in runs},
                                     {("check-only", 100_000, True)})
                    self.assertLess(min(r["elapsedNs"] for r in runs) / 100_000, 25)


if __name__ == "__main__":
    unittest.main()
