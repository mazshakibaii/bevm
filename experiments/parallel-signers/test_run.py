"""Tests for run.py and cases.py. The programs and the clock are fakes, so nothing is timed here."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("signers_run", HERE / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)
cases, blocks, shared = run.cases, run.blocks, run.shared


def block():
    """Nine transactions of one sender, of type 2 and legacy in turn."""
    txs = [b"\x02" + cases.encode([b"\x01", cases.number(n), b"", b"\x09", b"\x52\x08", b"\x22" * 20, b"", b"", [], b"", b"\x01", b"\x01"]) if n % 2
           else [cases.number(n), b"\x09", b"\x52\x08", b"\x22" * 20, b"", b"", b"\x25", b"\x01", b"\x01"] for n in range(9)]
    return cases.encode([[b"\x00"] * 15 + [b"\x07"], txs, [], []])


class Cases(unittest.TestCase):
    def test_rlp(self):
        # From the RLP specification.
        for raw, value in ((b"\x83dog", b"dog"), (b"\xc8\x83cat\x83dog", [b"cat", b"dog"]), (b"\x80", b""), (b"\xc0", []), (b"\x0f", b"\x0f"),
                           (b"\x82\x04\x00", b"\x04\x00"), (b"\xb8\x38" + b"a" * 56, b"a" * 56), (b"\xc7\xc0\xc1\xc0\xc3\xc0\xc1\xc0", [[], [[]], [[], [[]]]])):
            self.assertEqual((cases.decode(raw), cases.encode(value)), (value, raw))

    def test_points(self):
        # 1^3 + 7 = 8 and 5^3 + 7 = 132. libsecp256k1's own tests use 5 as an x without a point.
        self.assertEqual((cases.has_point(1), cases.has_point(5)), (True, False))

    def test_the_first_fault_gives_the_reason(self):
        early, header, both = cases.blocks(block())
        valid = cases.decode(block())
        self.assertEqual((early[2], cases.nonce(cases.decode(early[1])[1][0])), (cases.TOO_HIGH, 8))
        self.assertEqual((cases.decode(header[1])[0][15], cases.decode(header[1])[1]), (b"\x08", valid[1]))
        self.assertEqual((len(both), len({raw for _, raw, _ in both})), (6 + 4 * 9, 42))
        kinds = {"signature": cases.SIGNATURE, "delegation": cases.FUNDS}
        for name, raw, why in both:
            at = [int(part.split(" at ")[1]) for part in name.split(", ")]
            changed = [i for i, (a, b) in enumerate(zip(cases.decode(raw)[1], valid[1])) if a != b]
            self.assertEqual(changed, at, name)
            kind = name.split(" at ")[0]
            self.assertEqual(why, kinds.get(kind, cases.TOO_LOW if at[0] else cases.TOO_HIGH), name)


class Driver(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp, self.log, self.now = Path(temp.name), [], 10**9
        self.ns = {"bevm": 2_000_000, "revm": 1_000_000, "before": 1_000_000}
        self.why = lambda exe, why: why
        self.cpus = {3}
        for name in self.ns:
            (self.temp / name).write_text(name)
        for name in run.WORKLOADS:
            (self.temp / f"{name}.json").write_text(json.dumps({"id": name, "parent": "0x", "pre": {}, "blocks": ["0x" + block().hex()]}))
            (self.temp / f"{name}.geth.json").write_text(json.dumps({"hash": f"0x{name}", "gasUsed": 21000}))
        (self.temp / "large.json").write_text("{}")
        pairs = cases.blocks(block())
        reasons = {bytes(raw): why for _, raw, why in (*pairs[:2], *pairs[2])}

        def execute(exe, data, limit, *args):
            name, got = Path(exe).name, json.loads(data)
            reason = lambda raw: self.why(name, reasons[bytes.fromhex(raw[2:])][name == "revm"])
            if args == ("check",):
                return {"blocks": [{"status": "refused", "why": reason(raw)} for raw in got["blocks"]]}
            count = int(args[1])
            self.log.append((name, args[0], got["id"], count))
            self.now += self.ns[name] * count + 1
            t = {"elapsedNs": self.ns[name] * count, "iterations": count}
            return {**t, "why": reason(got["blocks"][0])} if args[0] == "refused" else {**t, "gasUsed": 21000, "hash": f"0x{got['id']}"}

        for target, name, new in ((blocks, "execute", execute), (blocks, "preflight", lambda *args: None), (blocks, "commit", lambda: {"commit": None}),
                                  (blocks.time, "monotonic_ns", lambda: self.now), (run, "quiet", lambda core: {}),
                                  (run.os, "sched_getaffinity", lambda pid: self.cpus), (shared, "quiet", None), (shared, "run_once", None),
                                  (blocks, "MEANING", None), (blocks, "PRIMARY", None)):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)

    def go(self, *options, out="out"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = run.main([*options, str(self.temp), str(self.temp), str(self.temp / out)])
        self.said = said.getvalue()
        path = self.temp / out / "result.json"
        return code, json.loads(path.read_text()) if path.exists() else None

    def test_one_cpu_also_compares_with_bevm_before(self):
        code, got = self.go()
        self.assertEqual((code, got["status"], got["primary"], len(got["runs"])), (0, "valid", "mixed whole", 1), self.said)
        one = got["runs"][0]
        self.assertEqual([x["ratio"] for x in one["comparison"].values()], [2.0, 2.0])
        self.assertEqual([(x["ratio"], len(x["pairs"])) for x in one["before"].values()], [(2.0, 36)] * 2)
        self.assertEqual({n: x["quartilesNs"] for n, x in one["refused"].items()}, {n: {"BEVM": [2_000_000] * 3, "REVM": [1_000_000] * 3} for n in ("early", "header")})
        self.assertEqual(set(one["files"]), {"before", "run.py", "cases.py", "RULE.md"})

    def test_several_cpus_do_not(self):
        for self.cpus in ({2, 3}, {0, 1, 2, 3}):
            code, got = self.go(out=str(len(self.cpus)))
            self.assertEqual((code, got["status"], got["runs"][0]["cpus"], "before" in got["runs"][0]), (0, "valid", len(self.cpus), False))

    def test_other_cpus_or_a_set_number_of_threads_are_refused(self):
        for self.cpus in ({0}, {0, 1}, {1, 2, 3}):
            self.assertEqual(self.go(), (1, None))
            self.assertIn("Pin the CPUs", self.said)
        self.cpus = {3}
        with mock.patch.dict(run.os.environ, {"BLOOD_THREADS": "4"}):
            self.assertEqual(self.go(), (1, None))
        self.assertEqual(self.log, [])

    def test_a_dry_run_shows_no_time(self):
        self.assertEqual(self.go("--check-only"), (0, None))
        for shown in ("elapsed", " ms", " us", " ns"):
            self.assertNotIn(shown, self.said)

    def test_a_block_refused_for_its_second_fault_stops_the_run(self):
        for name in ("bevm", "revm"):
            self.why = lambda exe, why: "other" if exe == name else why
            self.assertEqual(self.go("--check-only"), (1, None))
            self.assertIn(blocks.SIDES["AB"[name == "revm"]], self.said)

    def test_a_changed_program_makes_the_run_invalid(self):
        def why(exe, reason):
            if len(self.log) > 500:
                (self.temp / "before").write_text("another")
            return reason
        self.why = why
        code, got = self.go()
        self.assertEqual((code, got["status"]), (1, "invalid"))


if __name__ == "__main__":
    unittest.main()
