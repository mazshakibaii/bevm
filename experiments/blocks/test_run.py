"""Tests for run.py. The programs and the clock are fakes, so nothing is timed here."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("blocks_run", HERE / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

AT = "0x" + "11" * 20
FAULT = {"fault": "gas used", "bevm": "INVALID_GAS_USED", "revm": "gas", "geth": "invalid gas used"}


def geth(name):
    return {"geth": "1.17.12", "hash": f"0x{name}", "gasUsed": 21000, "stateRoot": "0x01", "receiptsRoot": "0x02", "receipts": ["0x03"],
            "requests": ["0x04"], "post": {AT: {"nonce": "0x1", "balance": "0x2", "code": "0x5f", "storage": {"0x01": "0x2a"}}},
            "refused": [FAULT] if name == "faults" else []}


def reply(name):
    """The answer of a right program, with other spellings of the numbers."""
    want = geth(name)
    post = {AT: {"nonce": "0x0001", "balance": "0x02", "code": "0x5f", "storage": {"0x" + "00" * 31 + "01": "0x2A"}}}
    first = {"status": "accepted", **{k: want[k] for k in run.VALUES}, "post": post}
    return {"blocks": [first] + [{"status": "refused", "why": "INVALID_GAS_USED or gas"} for _ in want["refused"]]}


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.now, self.log = 10**9, []
        self.ns = {"A": lambda turn: 2_000_000, "B": lambda turn: 1_000_000}
        self.spoil = {"A": lambda name, r: r, "B": lambda name, r: r}
        self.timing = lambda side, t: t
        (self.temp / "cases").mkdir()
        (self.temp / "tool/geth").mkdir(parents=True)
        (self.temp / "tool/RULE.md").write_text("the rule")
        sums = []
        for name in (*run.WORKLOADS, "faults"):
            for end, value in ((".json", {"id": name}), (".geth.json", geth(name))):
                text = json.dumps(value).encode()
                (self.temp / "cases" / (name + end)).write_bytes(text)
                sums.append(f"{hashlib.sha256(text).hexdigest()}  {name}{end}\n")
        (self.temp / "tool/geth/SHA256SUMS").write_text("".join(sums))
        for side in "AB":
            (self.temp / side).write_text(side)

        def fake(argv, input, capture_output, timeout):
            side, name = Path(argv[0]).name, json.loads(input)["id"]
            if argv[1:] == ["check"]:
                return SimpleNamespace(returncode=0, stdout=json.dumps(self.spoil[side](name, reply(name))).encode(), stderr=b"")
            part, n = argv[1], int(argv[2])
            self.log.append((side, f"{name} {part}", n))
            ns = self.ns[side](len(self.log)) * n
            self.now += ns + 1
            t = self.timing(side, {"elapsedNs": ns, "iterations": n, "gasUsed": 21000, "hash": f"0x{name}"})
            return SimpleNamespace(returncode=0, stdout=json.dumps(t).encode(), stderr=b"")

        shared = run.shared
        for target, name, new in ((run, "HERE", self.temp / "tool"), (run.subprocess, "run", fake), (run.time, "monotonic_ns", lambda: self.now),
                                  (shared, "quiet", lambda core: {"cpu": 0.0, "others": 0.0}), (run, "commit", lambda: {"commit": None}),
                                  (run.os, "sched_getaffinity", lambda pid: {3})):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *options, out="out"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main([*options, *(str(self.temp / x) for x in ("A", "B", "cases", out))])
        self.said = said.getvalue()
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_a_clean_run_reports_every_part_of_every_workload(self):
        code, got = self.go()
        self.assertEqual((code, got["status"], got["primary"], len(got["runs"])), (0, "valid", "mixed whole", 1))
        names = [f"{w} {p}" for w in ("mixed", "spread", "large") for p in ("whole", "rootless")]
        self.assertEqual(list(got["runs"][0]["comparison"]), names)
        for name in names:
            row = got["runs"][0]["comparison"][name]
            self.assertEqual((row["ratio"], len(row["pairs"])), (2.0, 36))
            self.assertEqual("".join(s for s, c, _ in self.log[-432:] if c == name), "ABBA" * 18)
        # The control before it has only REVM.
        self.assertEqual({s for s, _, _ in self.log[-864:-432]}, {"B"})
        self.assertEqual(set(got["hashes"]), {"bevm", "revm", "run.py", "workloads/run.py", "RULE.md", "mixed.json", "spread.json", "large.json"})

    def test_a_dry_run_asks_for_one_block_and_shows_no_time(self):
        # A time that would stand out.
        self.ns = {"A": lambda turn: 7_654_321, "B": lambda turn: 7_654_321}
        self.assertEqual(self.go("--check-only"), (0, None))
        self.assertEqual([n for _, _, n in self.log], [1] * 12)
        for shown in ("7654", "7.65", "7,65", "elapsed", " ms", " us"):
            self.assertNotIn(shown, self.said)

    def test_a_failed_control_is_repeated_once_and_never_shows_a_ratio(self):
        self.ns["B"] = lambda turn: 250_000 * (4 + turn * 7 % 5)
        code, got = self.go()
        self.assertEqual((code, got["status"], len(got["runs"])), (1, "inconclusive", 2))
        self.assertFalse(any("comparison" in one for one in got["runs"]))

    def test_another_block_in_a_later_batch_ends_the_run(self):
        for change in ({"hash": "0x00"}, {"gasUsed": 21001}, {"iterations": 1}, {"elapsedNs": 0}, {"elapsedNs": 10**12}, {"extra": 1}):
            with self.subTest(change=change):
                self.log.clear()
                self.timing = lambda side, t: {**t, **change} if len(self.log) > 300 else t
                code, got = self.go(out="-".join(change) + str(*change.values()))
                self.assertEqual((code, got["status"], len(got["runs"])), (1, "invalid", 1))

    def test_any_difference_from_geth_is_refused_before_a_block_is_timed(self):
        def value(field, new):
            return lambda r: r["blocks"][0].update({field: new})
        account = lambda r: r["blocks"][0]["post"][AT]
        for spoil in (value("hash", "0x00"), value("gasUsed", 21001), value("gasUsed", True), value("stateRoot", "0x00"), value("receiptsRoot", "0x00"),
                      value("receipts", []), value("requests", []), value("status", "refused"), value("post", {}),
                      lambda r: account(r).update(balance="0x3"), lambda r: account(r).update(nonce="0x2"), lambda r: account(r).update(code="0x"),
                      lambda r: account(r).update(storage={}), lambda r: account(r)["storage"].update({"0x2": "0x0"}),
                      lambda r: r["blocks"].append(r["blocks"][0])):
            for side in "AB":
                with self.subTest(side=side):
                    self.spoil[side] = lambda name, r: (spoil(r), r)[1] if name == "spread" else r
                    self.assertEqual(self.go("--check-only"), (1, None))
                    self.assertIn("refused", self.said)
                    self.spoil[side] = lambda name, r: r
        self.assertEqual(self.log, [])

    def test_a_fault_must_be_refused_for_its_reason(self):
        for answer in ({"status": "accepted"}, {"status": "unsupported", "why": "INVALID_GAS_USED or gas"}, {"status": "refused", "why": "other"}):
            for side in "AB":
                self.spoil = {s: lambda name, r: r for s in "AB"}
                self.spoil[side] = lambda name, r: {"blocks": [r["blocks"][0], answer]} if name == "faults" else r
                self.assertEqual(self.go("--check-only")[0], 1)
                self.assertIn("gas used", self.said)

    def test_only_the_pinned_inputs_are_taken(self):
        path = self.temp / "cases/large.json"
        path.write_text(path.read_text() + " ")
        self.assertEqual(self.go("--check-only")[0], 1)
        self.assertIn("large.json is not the pinned input", self.said)


if __name__ == "__main__":
    unittest.main()
