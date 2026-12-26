"""Issue #29 seam: corpus_score.py as a process. Offline, with fake engines.
Expected states, roots, logs and gas are the EELS literals already pinned in test_state_baseline."""
import hashlib
import json
import subprocess
import sys
import unittest

from tests import test_state_baseline as base
from tests.test_state_baseline import BAD_NONCE, GOOD, INPUTS, ORACLE, STATE, accepted, digest, lines

IDS = [f"{n:02}" for n in range(8)]
GROUPS = ["prague/eip1", "prague/eip10"]
# Answers correctly unless a case id is named in the behaviour.
ENGINE = """#
import json, os, subprocess, sys, time
GOOD, BAD = json.loads({good!r}), json.loads({bad!r})
ids = [json.loads(line)["id"] for line in sys.stdin]
with open({calls!r}, "a") as f:
    f.write(json.dumps(ids) + "\\n")
def reply(i):
    return dict(GOOD if int(i) % 2 == 0 else BAD, id=i)
{body}
for i in ids:
    print(json.dumps(reply(i)))
"""


class Corpus(unittest.TestCase):
    def setUp(self):
        base.Harness.setUp(self)
        self.inputs = [{**INPUTS[0], "id": i} for i in IDS]
        self.oracle = [{**ORACLE[int(i) % 2], "id": i} for i in IDS]
        self.manifest = [{"id": "case " + i, "key": "key-" + i, "caseId": i, "variant": 0, "variants": 1,
                          "json_path": f"state_tests/for_osaka/{GROUPS[int(i) // 4]}/x/y.json",
                          "expect": ("accepted", "invalid")[int(i) % 2],
                          "inputSha256": digest(a), "oracleSha256": digest(b)}
                         for i, a, b in zip(IDS, self.inputs, self.oracle)]
        self.save()

    def write(self, *_):
        pass

    def save(self):
        for name in ("inputs", "oracle", "manifest"):
            (self.dir / f"{name}.jsonl").write_text(lines(getattr(self, name)))
        self.freeze()

    def freeze(self, unsupported=()):
        """Write summary.json by hand, and a copy as the reviewed pins."""
        extra = sum(r["variants"] for r in unsupported)
        invalid = sum(r["expect"] == "invalid" for r in self.manifest)
        names = ("inputs.jsonl", "oracle.jsonl", "manifest.jsonl")
        text = json.dumps({
            "archive": {"bytes": 1, "sha256": "00" * 32},
            "totals": {"fixtures": len({r["key"] for r in self.manifest}) + len(unsupported),
                       "files": len({r["json_path"] for r in [*self.manifest, *unsupported]}),
                       "variants": len(self.manifest) + extra, "accepted": len(self.manifest) - invalid, "invalid": invalid,
                       "unsupportedFixtures": len(unsupported), "unsupportedVariants": extra},
            "sha256": {n: hashlib.sha256((self.dir / n).read_bytes()).hexdigest() for n in names},
            "unsupported": list(unsupported)})
        for name in ("summary.json", "pins.json"):
            (self.dir / name).write_text(text)

    def score(self, body="", *extra):
        engine, calls = self.dir / "engine.py", self.dir / "calls"
        engine.write_text(ENGINE.format(good=json.dumps(GOOD), bad=json.dumps(BAD_NONCE), calls=str(calls), body=body))
        out, summary = self.dir / "results.jsonl", self.dir / "report.json"
        for path in (out, summary, calls):
            path.unlink(missing_ok=True)
        done = subprocess.run([sys.executable, "-B", STATE / "corpus_score.py", self.dir, "--pins", self.dir / "pins.json",
                               "--engine", f"{sys.executable} {engine}", "--roots", f"{sys.executable} {self.dir}/roots.py",
                               "--out", out, "--summary", summary, "--batch", "4", "--jobs", "2", *extra],
                              capture_output=True, text=True, timeout=60)
        self.err = done.stderr
        self.calls = [json.loads(l) for l in calls.read_text().splitlines()] if calls.exists() else []
        self.summary = json.loads(summary.read_text()) if summary.exists() else None
        rows = {r["caseId"]: r for r in map(json.loads, out.read_text().splitlines())} if out.exists() else {}
        return done.returncode, rows

    def only(self, body, case, status, failure, *extra):
        code, rows = self.score(body, *extra)
        self.assertEqual((code, list(rows)), (1, IDS), self.err)
        self.assertEqual({i: (r["status"], r["class"]) for i, r in rows.items() if r["status"] != "pass"}, {case: (status, failure)})
        return rows

    def test_batches_cover_every_case_once(self):
        code, rows = self.score()
        self.assertEqual((code, list(rows), {r["status"] for r in rows.values()}), (0, IDS, {"pass"}), self.err)
        self.assertEqual(sorted(self.calls), [IDS[:4], IDS[4:]])
        self.assertEqual((self.summary["manifestCases"], self.summary["selected"], self.summary["status"]), (8, 8, {"pass": 8}))
        self.assertEqual(self.summary["groups"], {g: {"pass": 4} for g in GROUPS})
        self.assertEqual(self.summary["expect"], {"accepted": {"pass": 4}, "invalid": {"pass": 4}})

    def test_groups_are_named_alike_in_every_fork(self):
        for row in self.manifest:
            row["json_path"] = row["json_path"].replace("for_osaka", "for_amsterdam" if row["caseId"] < "02" else "for_cancuntopragueattime15k")
        self.save()
        self.score("", "--group", GROUPS[0])
        self.assertEqual(self.summary["groups"], {GROUPS[0]: {"pass": 4}})

    def test_wrong_fields_and_host_faults_keep_their_class(self):
        wrong = accepted()["post"]
        wrong[base.COINBASE]["balance"] = "0x010279"
        for change, status, failure in (({"gasUsed": 1}, "fail", "gas-used"), ({"logs": []}, "fail", "logs"),
                                        ({"post": wrong}, "fail", "state-root"), ({"success": False}, "fail", "success"),
                                        ({"gasUsed": "0x1"}, "error", "malformed")):
            with self.subTest(failure=failure):
                self.only(f"old = reply\nreply = lambda i: dict(old(i), **({change!r} if i == '02' else {{}}))", "02", status, failure)
        for said, failure in (("error", "engine-error"), ("unsupported", "unsupported")):
            self.only(f"old = reply\nreply = lambda i: dict(old(i), status={said!r}) if i == '03' else old(i)", "03", said, failure)
        self.only("old = reply\nreply = lambda i: dict(old(i), reason='SENDER_NOT_EOA') if i == '03' else old(i)",
                  "03", "fail", "wrong-exception")
        self.only("ids = [i for i in ids if i != '05']", "05", "error", "missing")

    def test_a_missing_status_in_the_oracle_is_not_compared(self):
        # Receipts before Byzantium have none. The rest is still checked.
        self.oracle[2]["success"] = None
        self.manifest[2]["oracleSha256"] = digest(self.oracle[2])
        self.save()
        fails = "old = reply\nreply = lambda i: dict(old(i), **({} if i == '02' else {{}}))"
        self.assertEqual(self.score(fails.format({"success": False}))[0], 0, self.err)
        self.only(fails.format({"success": False, "gasUsed": 1}), "02", "fail", "gas-used")
        self.only(fails.format({"success": None}), "02", "error", "malformed")

    def test_a_crash_costs_one_case(self):
        rows = self.only("if '05' in ids: sys.exit(3)", "05", "crash", "engine-crash")
        self.assertIn("exit status 3", rows["05"]["actual"])
        self.assertEqual(self.summary["faults"][0]["cases"], IDS[4:])

    def test_a_hang_with_a_child_holding_the_pipe_is_stopped(self):
        self.only("if '02' in ids: subprocess.run(['sleep', '50'])", "02", "timeout", "engine-timeout", "--timeout", "1")

    def test_unattributable_output_is_isolated(self):
        for text in ("not json", '{"id":null,"status":"error","reason":"x"}', '{"id":"zz","status":"error","reason":"x"}'):
            with self.subTest(text=text):
                self.only(f"if '06' in ids: print({text!r}); ids.remove('06')", "06", "error", "unattributable")

    def test_a_fault_that_does_not_recur_alone_still_fails_the_run(self):
        code, rows = self.score("if len(ids) == 4 and '00' in ids: sys.exit(3)")
        self.assertEqual((code, {r["status"] for r in rows.values()}), (1, {"pass"}))
        self.assertEqual((self.summary["unreproducedFaults"], self.summary["faults"][0]["cases"]), (1, IDS[:4]))

    def test_the_fault_wrapper_spoils_one_case(self):
        fault = f"{sys.executable} -B {STATE / 'corpus_fault.py'}"
        for kind, status, failure in (("gas", "fail", "gas-used"), ("post", "fail", "state-root"), ("logs", "fail", "logs"),
                                      ("status", "fail", "rejected-valid"), ("unsupported", "unsupported", "unsupported"),
                                      ("missing", "error", "missing"), ("crash", "crash", "engine-crash")):
            with self.subTest(kind):
                rows = self.only("", "02", status, failure, "--engine", f"{fault} {kind} 02 {sys.executable} {self.dir}/engine.py")
                self.assertEqual(rows["02"]["key"], "key-02")

    def test_a_wrong_second_root_program_is_caught(self):
        roots = f"{sys.executable} {self.dir}/roots.py"
        rows = self.only("", "02", "fail", "check-roots", "--check-roots",
                         f"{sys.executable} -B {STATE / 'corpus_fault.py'} root 02 {roots}")
        self.assertNotEqual(rows["02"]["actual"], rows["02"]["expected"])

    def test_a_shortened_or_unbound_freeze_is_refused(self):
        folder = self.dir / "summary.json"
        whole = folder.read_text()
        for name in ("inputs", "oracle", "manifest"):
            (self.dir / f"{name}.jsonl").write_text(lines(getattr(self, name)[:6]))
        self.assertEqual(self.score(), (2, {}))
        # Even with its summary rewritten to match, it differs from the reviewed pins.
        self.manifest = self.manifest[:6]
        pins = (self.dir / "pins.json").read_text()
        self.freeze()
        (self.dir / "pins.json").write_text(pins)
        self.assertEqual(self.score(), (2, {}))
        self.assertEqual(self.score("", "--manifest", self.dir / "manifest.jsonl"), (2, {}))
        folder.unlink()
        self.assertEqual(self.score("", "--manifest", self.dir / "manifest.jsonl"), (2, {}))
        self.assertIn("summary.json", self.err)
        folder.write_text(whole)

    def test_wrong_summary_totals_are_refused(self):
        good = json.loads((self.dir / "summary.json").read_text())
        for name in good["totals"]:
            with self.subTest(name):
                bad = json.dumps({**good, "totals": {**good["totals"], name: good["totals"][name] + 1}})
                for file in ("summary.json", "pins.json"):
                    (self.dir / file).write_text(bad)
                self.assertEqual(self.score(), (2, {}))

    def test_fixtures_the_freeze_could_not_convert_stay_in_the_denominator(self):
        other = {"id": "chain five", "key": "key-5", "json_path": "state_tests/for_osaka/prague/eip5/x.json",
                 "variants": 2, "reason": "chain id 5"}
        self.freeze([other])
        code, rows = self.score()
        self.assertEqual((code, len(rows)), (1, 10), self.err)
        self.assertEqual(self.summary["status"], {"pass": 8, "unsupported": 2})
        self.assertEqual([r["actual"] for r in rows.values() if r["key"] == "key-5"], ["chain id 5"] * 2)
        code, rows = self.score("", "--group", "prague/eip5")
        self.assertEqual((code, len(rows), self.calls), (1, 2, []), self.err)

    def test_a_dead_engine_does_not_isolate_forever(self):
        code, rows = self.score("sys.exit(3)", "--isolate", "2", "--jobs", "1")
        self.assertEqual((code, {r["status"] for r in rows.values()}), (1, {"crash"}))
        self.assertLess(len(self.calls), 9)

    def test_filters_select_without_hiding_the_denominator(self):
        for args, want in ((["--group", "prague/eip1"], IDS[:4]), (["--group", "prague"], IDS), (["--key", "key-03"], ["03"]),
                           (["--key", "05", "--key", "key-01"], ["01", "05"]), (["--group", "prague/eip10", "--key", "key-05"], ["05"])):
            with self.subTest(args=args):
                code, rows = self.score("", *args)
                self.assertEqual((code, list(rows), self.summary["manifestCases"]), (0, want, 8), self.err)
        for args in (["--key", "nope"], ["--group", "prague/eip"], ["--group", "prague/eip10", "--key", "key-01"]):
            self.assertEqual(self.score("", *args), (2, {}))

    def test_rerun_selects_earlier_non_passes(self):
        self.score("if '05' in ids: sys.exit(3)")
        old = self.dir / "old.jsonl"
        (self.dir / "results.jsonl").rename(old)
        code, rows = self.score("", "--rerun", old)
        self.assertEqual((code, list(rows)), (0, ["05"]), self.err)

    def test_unsound_inputs_stop_the_run(self):
        def damage(row, **change):
            old = dict(row)
            row.update(change)
            self.save()
            self.assertEqual(self.score(), (2, {}), change)
            row.clear()
            row.update(old)
        damage(self.oracle[0], gasUsed=1)
        damage(self.manifest[1], expect="accepted")
        damage(self.manifest[1], variants=2)
        self.oracle[0]["stateRoot"] = "0x" + "11" * 32
        self.manifest[0]["oracleSha256"] = digest(self.oracle[0])
        self.save()
        self.assertEqual(self.score(), (2, {}))
        self.assertIn("disagrees with EELS", self.err)

    def test_corpus_reasons_name_one_exception_each(self):
        # Wording from Display in pinned REVM 6b2e655b and alloy-consensus 2.9.1, names from EELS.
        tables = ["--reasons", STATE / "revm/reasons.json", "--reasons", STATE / "corpus_reasons.json"]
        cases = (("nonce 4 too low, expected 5", "NONCE_MISMATCH_TOO_LOW"),
                 ("reject transactions from senders with deployed code", "SENDER_NOT_EOA"),
                 ("transaction gas limit (16777217) is greater than the cap (16777216)", "GAS_LIMIT_EXCEEDS_MAXIMUM"),
                 ("caller gas limit exceeds the block gas limit", "GAS_ALLOWANCE_EXCEEDED"),
                 ("invalid chain ID", "INVALID_CHAINID"),
                 ("create initcode size limit", "INITCODE_SIZE_EXCEEDED"),
                 ("priority fee is greater than max fee", "PRIORITY_GREATER_THAN_MAX_FEE_PER_GAS"),
                 ("empty blobs", "TYPE_3_TX_ZERO_BLOBS"),
                 ("too many blobs, have 7, max 6", "TYPE_3_TX_BLOB_COUNT_EXCEEDED"),
                 ("blob version not supported", "TYPE_3_TX_INVALID_BLOB_VERSIONED_HASH"),
                 ("blob gas price (2) is greater than max fee per blob gas (1)", "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS"),
                 ("empty authorization list", "TYPE_4_EMPTY_AUTHORIZATION_LIST"),
                 ("signature: Failed to recover the signer", "INVALID_SIGNATURE_VRS"),
                 ("transaction decode: invalid parity value", "INVALID_SIGNATURE_VRS"),
                 ("transaction decode: invalid bool value, must be 0 or 1", "INVALID_SIGNATURE_VRS"),
                 ("signature: chain ID before EIP-155", "INVALID_SIGNATURE_VRS"),
                 ("Eip2930 is not supported", "TYPE_1_TX_PRE_FORK"), ("Eip1559 is not supported", "TYPE_2_TX_PRE_FORK"),
                 ("Eip4844 is not supported", "TYPE_3_TX_PRE_FORK"), ("Eip7702 is not supported", "TYPE_4_TX_PRE_FORK"))
        self.inputs, self.manifest, self.oracle = self.inputs[:1], self.manifest[:1], self.oracle[:1]
        refused = {**ORACLE[1], "id": "00"}
        for reason, name in cases:
            for expected, code in ((name, 0), ("NOT_THIS_ONE", 1)):
                with self.subTest(reason=reason, expected=expected):
                    self.oracle = [{**refused, "exception": [expected]}]
                    self.manifest[0].update(expect="invalid", oracleSha256=digest(self.oracle[0]))
                    self.save()
                    got, rows = self.score(f"reply = lambda i: dict(BAD, id=i, reason={reason!r})", *tables)
                    self.assertEqual((got, rows["00"].get("class")), (code, "wrong-exception" if code else None), self.err)
        # One decoder message covers both type 3 and type 4 creation, so it must stay unexplained.
        got, rows = self.score("reply = lambda i: dict(BAD, id=i, reason='transaction decode: unexpected length')", *tables)
        self.assertEqual((got, rows["00"]["class"]), (1, "unclassified-rejection"))


if __name__ == "__main__":
    unittest.main()
