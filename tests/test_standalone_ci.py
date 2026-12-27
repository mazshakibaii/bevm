"""What keeps the standalone checks honest: the counts CI accepts, the refusals, and the place of the steps in the workflow."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/release"))
import standalone_check as check

SCRIPT = ROOT / "tools/release/standalone.sh"
# The row of a case whose block hash is not in the fixture, and the summary of three cases with one of them.
UNKNOWN = {"status": "unsupported", "class": "unsupported", "actual": check.UNSUPPORTED["actual"], "expected": None}
WITH_UNKNOWN = {"status": {"pass": 2, "unsupported": 1}, "class": {"unsupported": 1},
                "expect": {"accepted": {"pass": 1, "unsupported": 1}, "invalid": {"pass": 1}}}


class Corpus(unittest.TestCase):
    """An invented corpus of three cases. The real one has its own pinned counts."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.manifest = [{"caseId": c, "key": "k" + c, "expect": e} for c, e in (("a", "accepted"), ("b", "accepted"), ("c", "invalid"))]
        self.rows = [{"caseId": r["caseId"], "key": r["key"], "status": "pass"} for r in self.manifest]

    def problems(self, rows=None, name="osaka", unsupported=None, **summary):
        def dump(name, values):
            (self.dir / name).write_text("".join(json.dumps(v) + "\n" for v in values))
            return hashlib.sha256((self.dir / name).read_bytes()).hexdigest()
        digests = {"manifest": dump("manifest.jsonl", self.manifest), "inputs": "1", "oracle": "2"}
        results = dump(f"{name}.jsonl", self.rows if rows is None else rows)
        whole = {"manifestCases": 3, "selected": 3, "status": {"pass": 3}, "class": {}, "faults": [], "unreproducedFaults": 0,
                 "expect": {"accepted": {"pass": 2}, "invalid": {"pass": 1}}, "sha256": {**digests, "results": results}}
        (self.dir / f"{name}.json").write_text(json.dumps({**whole, **summary}))
        pins = {"totals": {"variants": 3, "accepted": 2, "invalid": 1}, "sha256": {k + ".jsonl": v for k, v in digests.items()}}
        (self.dir / "pins.json").write_text(json.dumps(pins))
        return check.corpus(self.dir, name, self.dir / "manifest.jsonl", pins, unsupported)

    def test_a_whole_pass_is_accepted(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems(name="amsterdam"), [])

    def test_every_other_result_is_refused(self):
        a, b, c = self.rows
        for name, rows in (("missing", [a, b]), ("repeated", [a, b, b]), ("extra", [a, b, c, {**c, "caseId": "d"}]), ("empty", []),
                           ("other key", [a, b, {**c, "key": "ka"}]), ("detail", [a, b, {**c, "class": "gas-used"}]),
                           *((s, [a, b, {**c, "status": s}]) for s in ("fail", "unsupported", "error", "crash", "timeout"))):
            with self.subTest(name):
                self.assertTrue(self.problems(rows))

    def test_a_summary_that_disagrees_is_refused(self):
        for change in ({"selected": 2}, {"status": {"pass": 2, "unsupported": 1}}, {"faults": [{}]}, {"unreproducedFaults": 1},
                       {"class": {"gas-used": 1}}, {"expect": {"accepted": {"pass": 3}}}, {"sha256": {}}):
            with self.subTest(change):
                self.assertTrue(self.problems(**change))

    def test_one_named_case_is_unsupported_and_no_other(self):
        self.manifest[1]["id"] = check.UNSUPPORTED["test"] + "[fork_Berlin-state_test]"
        a, b, c = self.rows
        unknown, whole = UNKNOWN, WITH_UNKNOWN
        self.assertEqual(self.problems([a, {**b, **unknown}, c], unsupported="b", **whole), [])
        for name, rows, summary in (
                ("it passes", [a, b, c], {}), ("it is missing", [a, c], whole), ("it fails", [a, {**b, **unknown, "status": "fail"}, c], whole),
                ("another reason", [a, {**b, **unknown, "actual": "fork Berlin"}, c], whole),
                ("another case", [{**a, **unknown}, b, c], whole),
                ("a second one", [{**a, **unknown}, {**b, **unknown}, c], {"status": {"pass": 1, "unsupported": 2}, "class": {"unsupported": 2},
                                                                         "expect": {"accepted": {"unsupported": 2}, "invalid": {"pass": 1}}}),
                ("a second one that the summary hides", [a, {**b, **unknown}, {**c, **unknown}], whole),
                ("a summary without it", [a, {**b, **unknown}, c], {})):
            with self.subTest(name):
                self.assertTrue(self.problems(rows, unsupported="b", **summary))
        with self.subTest("not named"):
            self.assertTrue(self.problems([a, {**b, **unknown}, c], **whole))
        with self.subTest("the case of another test"):
            self.manifest[1]["id"] = "tests/frontier/opcodes/test_other.py::test_other[fork_Berlin-state_test]"
            self.assertTrue(self.problems([a, {**b, **unknown}, c], unsupported="b", **whole))

    def test_the_runner_gets_the_list_and_the_verdict(self):
        """run.sh starts what the first call prints, and the second decides whether it goes on."""
        def call(*args):
            with mock.patch.object(sys, "argv", ["standalone_check.py", *args]), contextlib.redirect_stdout(io.StringIO()) as out:
                check.main()
            return out.getvalue().splitlines()
        self.assertEqual([line.split() for line in call()], [[fork, *paths] for fork, paths in check.CORPORA.items()])
        for fork, printed in (("osaka", "osaka: 3 of 3 pass"), ("berlin", "berlin: 2 of 3 pass, and b is unsupported, see unsupported.json")):
            if fork == "berlin":
                self.manifest[1]["id"] = check.UNSUPPORTED["test"] + "[fork_Berlin-state_test]"
                self.rows[1] |= UNKNOWN
            with self.subTest(fork), mock.patch.object(check, "CORPORA", {fork: (".", self.dir / "pins.json")}), \
                    mock.patch.dict(check.UNSUPPORTED, cases={"berlin": "b"}):
                self.assertEqual(self.problems(name=fork, unsupported={"berlin": "b"}.get(fork), **(WITH_UNKNOWN if fork == "berlin" else {})), [])
                self.assertEqual(call(str(self.dir), str(self.dir)), [printed])
                (self.dir / f"{fork}.jsonl").unlink()
                with self.assertRaisesRegex(SystemExit, f"^REFUSED {fork}: unreadable"):
                    call(str(self.dir), str(self.dir))

    def test_the_committed_totals_are_the_whole_corpus(self):
        totals = {fork: json.loads((ROOT / pins).read_text())["totals"] for fork, (_, pins) in check.CORPORA.items()}
        self.assertEqual({fork: (t["accepted"], t["invalid"]) for fork, t in totals.items()}, {
            "osaka": (13849, 815), "amsterdam": (15872, 1035), "prague": (13125, 794), "cancun": (10984, 594), "shanghai": (3785, 303),
            "paris": (3598, 291), "london": (3583, 291), "berlin": (3435, 158), "istanbul": (2637, 15), "constantinoplefix": (2510, 15),
            "byzantium": (2317, 15), "spuriousdragon": (946, 15), "tangerinewhistle": (870, 11), "homestead": (872, 11), "frontier": (806, 7)})

    def test_each_fork_up_to_cancun_has_one_unsupported_case(self):
        """REVM's adapter can't answer it either, and its reviewed score names the case."""
        found = {}
        for fork in set(check.CORPORA) - {"osaka", "amsterdam"}:
            missed = json.loads((ROOT / check.CORPORA[fork][1]).read_text())["revm"]["nonPasses"]
            found |= {fork: r["caseId"] for r in missed if r["actual"] == "hash of block 0 is not in the input"}
        self.assertEqual(len(found), 12)
        self.assertNotIn("prague", found)
        self.assertEqual(check.UNSUPPORTED["cases"], found)


class Blocks(unittest.TestCase):
    """The two reports of the block tests, built from the committed pins: Prague with one thread, the rest with four."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        pins = json.loads(check.BLOCKS.read_text())
        networks = {n: {"pass": p["tests"]} for n, p in pins["networks"].items() if n != "Prague"}
        self.report = {"engine": "any", "pinsSha256": hashlib.sha256(check.BLOCKS.read_bytes()).hexdigest(), "pinnedTests": 83611,
                       "selected": {"tests": 67071, "blocks": 84167}, "status": {"pass": 67071}, "class": {},
                       "networks": networks, "faults": [], "failures": []}
        self.prague = self.report | {"selected": {"tests": 16540, "blocks": 18931}, "status": {"pass": 16540}, "networks": {"Prague": {"pass": 16540}}}

    def problems(self, prague=None, **change):
        for name, report in zip(check.BLOCK_REPORTS, (self.prague | (prague or {}), self.report | change), strict=True):
            (self.dir / name).write_text(json.dumps(report))
        return check.blocks(self.dir)

    def test_every_test_has_to_pass(self):
        self.assertEqual(self.problems(), [])
        # The totals hide the failure here, so that only the list can give it away.
        self.assertIn("failures is", " ".join(self.problems(failures=[{"id": "0" * 16, "class": "wrong-exception"}])))
        self.assertIn("faults is", " ".join(self.problems({"faults": [{}]})))

    def test_a_run_of_less_or_with_other_totals_is_refused(self):
        networks = self.report["networks"]
        for change in ({"selected": {"tests": 67070, "blocks": 84167}}, {"selected": {"tests": 67071, "blocks": 84166}}, {"pinnedTests": 83610},
                       {"status": {"pass": 67070, "error": 1}}, {"status": {"pass": 67070}}, {"class": {"post": 1}},
                       {"networks": networks | {"Paris": {"pass": 4382}}},
                       {"faults": [{}]}, {"pinsSha256": "0"}):
            with self.subTest(change):
                self.assertEqual(len(self.problems(**change)), 1)
        # A network in neither report, or in both.
        self.assertTrue(self.problems(networks={n: c for n, c in networks.items() if n != "Paris"}))
        self.assertTrue(self.problems(self.report))
        self.assertTrue(self.problems(**self.prague))

    def test_one_network_runs_with_one_thread_and_the_others_with_several(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            text = SCRIPT.read_text()
            lines = text[text.index("# The block program recovers signers"):text.index("[[ $(sha256sum < \"$bin\")")]
            (root / "adapters/block").mkdir(parents=True)
            (root / "adapters/block/score.py").write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
            (root / "evidence/block-corpus").mkdir(parents=True)
            (root / "evidence/block-corpus/summary.json").write_bytes(check.BLOCKS.read_bytes())
            script = 'set -euo pipefail\npart() { shift; "$@"; }\nS=/s out=/o engine="/a b/engine"\n' + lines
            done = subprocess.run(["bash", "-c", script], cwd=root, check=True, capture_output=True, text=True)
        runs = {}
        for line in done.stdout.splitlines():
            args = json.loads(line)
            engine = shlex.split(args[args.index("--engine") + 1])
            self.assertEqual((engine[0], engine[2]), ("env", "/a b/engine"))
            runs[engine[1], args[args.index("--out") + 1]] = [a.removeprefix("--network=") for a in args if a.startswith("--network=")]
        one, several = (f"/o/tests/{name}" for name in check.BLOCK_REPORTS)
        others = [n for n in json.loads(check.BLOCKS.read_text())["networks"] if n != "Prague"]
        self.assertEqual(runs, {("BLOOD_THREADS=1", one): ["Prague"], ("BLOOD_THREADS=4", several): others})


class Prepared(unittest.TestCase):
    """prepare.sh always freezes every corpus that the checks score."""

    def test_the_older_forks_are_not_an_option(self):
        text = (ROOT / "tools/evm/prepare.sh").read_text()
        self.assertRegex(text, r"(?m)^for part in build osaka 'corpus corpus29 Osaka' 'corpus amsterdam Amsterdam' older; do ")
        with tempfile.TemporaryDirectory() as temp:
            done = subprocess.run(["bash", ROOT / "tools/evm/prepare.sh", temp + "/new", "--older"], capture_output=True, text=True)
            self.assertEqual((done.returncode, "Usage" in done.stderr, os.listdir(temp)), (2, True, []))


class Counts(unittest.TestCase):
    def test_only_a_positive_count_on_the_last_line_is_a_pass(self):
        self.assertEqual(check.passed("building\nok 12 passed\n"), 12)
        for log in ("", "ok 0 passed\n", "ok 12 passed\nskipped 1\n", "ok 12 passed, 1 skipped\n", "12 passed\n", "not ok 3 passed\n"):
            with self.subTest(log), self.assertRaises(ValueError):
                check.passed(log)


class Refusals(unittest.TestCase):
    def test_it_refuses_before_it_builds(self):
        with tempfile.TemporaryDirectory() as temp:
            new = str(Path(temp) / "new")
            for args, why in (([], "Usage"), ([new], "Usage"), ([new, "--fast", temp], "Usage"), ([temp, "--prepared", temp], "exists"),
                              ([str(ROOT / "new"), "--prepared", temp], "outside"), ([new, "--prepared", temp], "prepare.sh")):
                with self.subTest(args):
                    done = subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn(why, done.stderr)
                    self.assertFalse(Path(new).exists())


class Run(unittest.TestCase):
    """The whole script on a small invented checkout, up to the corpus check, which must refuse to pass without rows. Its `blood`
    only makes the file that it should build."""

    def run_with(self, **scripts):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root, prepared = Path(temp.name) / "checkout", Path(temp.name) / "prepared"
        files = {"build.sh": 'printf "#!/bin/sh\\n" > "$1"; chmod +x "$1"', "tests/run.sh": "echo ok 1 passed",
                 **{f"{n}/test.sh": "echo ok 1 passed" for n in ("consumer", "crypto", "curves", "diff", "direct", "pairing")},
                 "../adapters/block/freeze.py": "", "../adapters/block/score.py": "",
                 "../bin/blood": '#!/bin/sh\n[ "$*" = "build bevm_block_cli.main --release -o $5" ] && echo made > "$5"', **scripts}
        for name, text in files.items():
            if text is not None:
                (root / "standalone" / name).parent.mkdir(parents=True, exist_ok=True)
                (root / "standalone" / name).write_text(text + "\n")
        (root / "tools/release").mkdir(parents=True)
        for name in ("standalone.sh", "standalone_check.py", "clean-env.sh"):
            (root / "tools/release" / name).write_bytes((ROOT / "tools/release" / name).read_bytes())
        (root / "bin/blood").chmod(0o755)
        for name in ("standalone/tests/unsupported.json", "evidence/block-corpus/summary.json", *(pins for _, pins in check.CORPORA.values())):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((ROOT / name).read_bytes())
        prepared.mkdir()
        (prepared / "env").write_text(f"PATH={root}/bin:$PATH\n")  # Its downloads outlast the run.
        git = ["git", "-C", root, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
            subprocess.run([*git, *args], check=True, capture_output=True)
        out = Path(temp.name) / "out"
        done = subprocess.run(["bash", root / "tools/release/standalone.sh", out, "--prepared", prepared], capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("VERIFIED standalone", done.stdout)
        self.assertFalse((out / "summary.json").exists())
        return done.stderr

    def test_each_failure_stops_it_and_is_named(self):
        for name, script, why in (("build.sh", "exit 3", "build failed"), ("build.sh", ":", "made no program"),
                                  ("curves/test.sh", "echo ok 1 passed; exit 1", "test-curves failed"), *((f"{n}/test.sh", None, f"{n}/test.sh is missing") for n in ("consumer", "crypto", "curves", "diff", "direct", "pairing")),
                                  ("tests/run.sh", "exit 1", "test-signed-transactions failed"), ("tests/run.sh", "echo x >> \"$1\"", "program changed"),
                                  ("crypto/test.sh", "touch left-over", "checkout changed"), ("tests/run.sh", "echo ok 1 passed", "REFUSED"),
                                  ("../bin/blood", "#!/bin/sh\nexit 1", "build-block failed"), ("../adapters/block/freeze.py", "raise SystemExit(2)", "freeze-blocks failed"),
                                  ("../adapters/block/score.py", "raise SystemExit(1)", "blocks-one-thread failed"), ("../adapters/block/score.py", "", "blocks: unreadable")):
            with self.subTest(name=name, script=script):
                self.assertIn(why, self.run_with(**{name: script}))


class Vectors(unittest.TestCase):
    """The pairing test keeps go-ethereum's vectors between runs. Only the pinned bytes may be used or kept."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.kept = Path(temp.name) / "kept"
        spec = importlib.util.spec_from_file_location("pairing_check", ROOT / "standalone/pairing/tests/check.py")
        self.check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.check)
        self.remote = {"a": b"[1]", "b": b"[2]"}
        self.check.FILES, self.check.DIGEST = dict.fromkeys("ab", 1), hashlib.sha256(b"[1][2]").hexdigest()

    def load(self, **env):
        with mock.patch.dict(os.environ, env), mock.patch.object(
                self.check.subprocess, "check_output", side_effect=lambda command: self.remote[command[-1][-6]]) as curl:
            if not env:
                os.environ.pop("BEVM_VECTORS", None)
            return self.check.load(), curl.call_count

    def test_only_the_pinned_vectors_are_kept_and_reused(self):
        want, kept = {"a": [1], "b": [2]}, {"BEVM_VECTORS": str(self.kept)}
        self.assertEqual(self.load(), (want, 2))
        self.assertEqual(self.load(**kept), (want, 2))
        self.assertEqual(self.load(**kept), (want, 0))
        for spoil in (lambda path: path.write_bytes(b"[3]"), Path.unlink):
            spoil(self.kept / "b.json")
            self.assertEqual(self.load(**kept), (want, 2))
            self.assertEqual(self.load(**kept), (want, 0))
        self.remote["a"] = b"[4]"
        (self.kept / "a.json").unlink()
        with self.assertRaisesRegex(SystemExit, "not the pinned ones"):
            self.load(**kept)
        self.assertFalse((self.kept / "a.json").exists())


class Downloads(unittest.TestCase):
    def test_a_kept_file_that_is_not_the_pinned_one_is_fetched_again_and_then_refused(self):
        """Here `curl` only delivers something else, so each script must ask for its first file once and stop."""
        for script, setting, first in (("bevm_native/native/build.sh", "BEVM_NATIVE_SOURCES", "libssl.deb"),
                                       ("crypto/test.sh", "BEVM_VECTORS", "ecRecover.json")):
            with self.subTest(script), tempfile.TemporaryDirectory() as temp:
                kept, calls = Path(temp) / "kept", Path(temp) / "calls"
                kept.mkdir()
                (kept / first).write_text("kept from another version\n")
                fake = Path(temp) / "curl"
                fake.write_text(f'#!/bin/bash\necho x >> "{calls}"\necho wrong > "${{@: -1}}"\n')
                fake.chmod(0o755)
                done = subprocess.run(["bash", ROOT / "standalone" / script, Path(temp) / "new"], capture_output=True, text=True,
                                      env={"PATH": f"{temp}:{os.environ['PATH']}", setting: str(kept)})
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual((calls.read_text(), (kept / first).read_text()), ("x\n", "wrong\n"), done.stderr)


class Workflow(unittest.TestCase):
    """What runs when. The release gate requires both parts of the native job."""

    def setUp(self):
        self.text = text = (ROOT / ".github/workflows/boat.yml").read_text()
        self.jobs = {m[1]: m[2] for m in re.finditer(r"^  ([a-z]+):\n((?:(?:    .*)?\n)+)", text.split("\njobs:\n")[1], re.M)}

    def test_every_check_runs_and_none_can_hide_a_failure(self):
        self.assertEqual(set(self.jobs), {"scope", "verify", "native", "gate", "release"})
        self.assertIn("        script: ${{ fromJSON(needs.scope.outputs.quick) }}\n", self.jobs["verify"])
        self.assertIn("        part: [engine, standalone]\n", self.jobs["native"])
        for name, job in self.jobs.items():
            with self.subTest(name):
                self.assertNotIn("continue-on-error", job)
        for name in ("verify", "native"):
            self.assertIn("      fail-fast: false\n", self.jobs[name])
        self.assertIn("      - run: bash ${{ matrix.script }}\n", self.jobs["verify"])
        # Without `if`, so a scope that fails skips it, and the gate accepts nothing but its success.
        self.assertIn("    needs: scope\n    runs-on:", self.jobs["verify"])
        self.assertIn("    needs: scope\n    if: needs.scope.outputs.native == 'true'\n", self.jobs["native"])

    def test_each_part_runs_its_own_verification(self):
        """Run the step itself, with a `bash` that only prints what it was given."""
        step = next(s for s in self.jobs["native"].split("      - name: ") if s.startswith("Verify"))
        self.assertNotRegex(step, r"(?m)^ +if:")
        script = textwrap.dedent(step.split("        run: |\n")[1])
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "bash"
            fake.write_text('#!/bin/sh\necho "$@"\n[ "$FAILS" != "$1" ]\n')
            fake.chmod(0o755)

            def call(part, fails="", reuse=""):
                done = subprocess.run(["/bin/bash", "-e", "-c", script], capture_output=True, text=True, env={
                    "PATH": f"{temp}:{os.environ['PATH']}", "RUNNER_TEMP": "/t", "S": "/s", "PART": part, "LINKER": "--pin-linker", "FAILS": fails, "REUSE": reuse})
                return done.returncode, done.stdout.splitlines()
            engine = "tools/release/verify.sh /t/verified --prepared /s --expect evidence/release-readiness/engine.sha256 --pin-linker"
            alone = ["tools/evm/prepare.sh /s", "tools/release/standalone.sh /t/verified --prepared /s"]
            self.assertEqual(call("engine"), (0, [engine]))
            self.assertEqual(call("engine", reuse="abc"), (0, [engine + " --reuse abc"]))
            self.assertEqual(call("standalone"), (0, alone))
            self.assertNotEqual(call("other")[0], 0)
            for part, fails in (("engine", "tools/release/verify.sh"), ("standalone", "tools/evm/prepare.sh"), ("standalone", "tools/release/standalone.sh")):
                with self.subTest(fails):
                    self.assertNotEqual(call(part, fails)[0], 0)

    def test_the_results_of_every_corpus_are_kept(self):
        for path in ("summary.json", "engine.sha256", "logs", "replay/*.*", "replay/amsterdam", "tests/*.*"):
            self.assertIn(f"            ${{{{ runner.temp }}}}/verified/{path}\n", self.jobs["native"])

    def test_kept_test_data_is_only_what_a_digest_checks(self):
        """Programs and Python environments are made again in every run. A changed pin must miss the kept copy."""
        kept = re.search(r"\n  DATA: \|\n((?:    .*\n)+)", self.text)[1].split()
        self.assertEqual(kept, ["{0}/bevm-env/" + name for name in (
            ".bevm-env", "fixtures.tar.gz", "osaka", "corpus29", "amsterdam", "older", "sources", "vectors")])
        # Under the runner's own directory, because two runners may share a machine.
        self.assertEqual(self.text.count("path: ${{ format(env.DATA, runner.temp) }}\n"), 3)
        self.assertEqual(self.text.count(" S: ${{ runner.temp }}/bevm-env\n"), 1)
        self.assertNotIn("/tmp/", self.text)
        named = re.findall(r"'([^']+)'", re.search(r"hashFiles\((.*?)\) \}\}", self.text, re.S)[1])
        for name in named:
            self.assertTrue(list(ROOT.glob(name)), name)
        # Every file that pins or makes one of them.
        self.assertLessEqual({"parity/data/release.json", "tools/evm/prepare.sh", "adapters/state/extract.py", "adapters/state/corpus_freeze.py",
                              "adapters/state/harness.py", "evidence/state-baseline/manifest.jsonl", "evidence/*-corpus/*.json",
                              "standalone/bevm_native/native/build.sh", "standalone/crypto/test.sh", "standalone/pairing/tests/check.py"}, set(named))

    def test_the_host_keeps_its_security_settings(self):
        self.assertNotIn("sysctl", "".join(self.jobs.values()))

    def test_the_gate_needs_every_part(self):
        self.assertIn("    needs: [scope, verify, native]\n    if: always()\n", self.jobs["gate"])
        for line in ("QUICK: ${{ needs.verify.result }}", "NATIVE: ${{ needs.native.result }}", "NEEDED: ${{ needs.scope.outputs.native }}"):
            self.assertIn(line, self.jobs["gate"])

    def test_what_decides_whether_the_native_run_is_needed(self):
        """The scripts have their own tests in test_ci.py. Here a `bash` answers false for either, and prints which one it was."""
        self.assertIn("      native: ${{ steps.scope.outputs.native }}\n", self.jobs["scope"])
        step = next(s for s in self.jobs["scope"].split("      - name: ") if s.startswith("Decide"))
        script = textwrap.dedent(step.split("        run: |\n")[1])
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "bash"
            fake.write_text('#!/bin/sh\necho "$@" >&2\necho "${ANSWER-native=false}"\n')
            fake.chmod(0o755)
            for event, ref, data, ran, want in (
                    ("pull_request", "refs/pull/1/merge", "", "tools/ci/plan.sh HEAD^1 HEAD", "native=false"),
                    ("push", "refs/heads/main", "true", "tools/ci/merged.sh old new", "native=false"),
                    ("push", "refs/heads/main", "", "", "native=true"),  # This run then keeps the data for the pull requests after it.
                    ("push", "refs/heads/main", "false", "", "native=true"),
                    ("workflow_dispatch", "refs/heads/main", "true", "", "native=true"), ("", "", "", "", "native=true")):
                with self.subTest(event=event, data=data):
                    out = Path(temp) / "out"
                    out.write_text("")
                    done = subprocess.run(["/bin/bash", "-e", "-o", "pipefail", "-c", script], capture_output=True, text=True, env={
                        "PATH": f"{temp}:{os.environ['PATH']}", "GITHUB_EVENT_NAME": event, "GITHUB_REF": ref, "DATA_KEPT": data,
                        "BEFORE": "old", "GITHUB_SHA": "new", "GITHUB_OUTPUT": str(out)})
                    self.assertEqual((done.returncode, done.stderr.strip(), out.read_text().strip()), (0, ran, want))

    def test_the_gate_passes_only_verified_commits(self):
        step = textwrap.dedent(self.jobs["gate"].split("        run: |\n")[1])
        for quick, native, needed, passes in (
                ("success", "success", "true", True), ("success", "skipped", "false", True),
                ("success", "skipped", "true", False), ("success", "skipped", "", False),
                ("success", "failure", "true", False), ("success", "cancelled", "true", False),
                ("failure", "success", "true", False), ("cancelled", "skipped", "false", False)):
            with self.subTest(quick=quick, native=native, needed=needed):
                done = subprocess.run(["bash", "-e", "-c", step], capture_output=True,
                                      env={**os.environ, "QUICK": quick, "NATIVE": native, "NEEDED": needed})
                self.assertEqual(done.returncode == 0, passes)

    def test_only_a_verified_push_to_main_can_publish(self):
        release = self.jobs["release"]
        # Both, so that GitHub skips it unless the native job ran and passed.
        self.assertIn("    needs: [native, gate]\n", release)
        self.assertIn("    if: github.ref == 'refs/heads/main' && github.event_name == 'push'\n", release)
        self.assertEqual([name for name, job in self.jobs.items() if "write" in job], ["release"])
        # What it compares, and the history to do so. test_ci.py runs the step itself.
        for line in ("fetch-depth: 0", "BEFORE: ${{ github.event.before }}", "GH_TOKEN: ${{ github.token }}"):
            self.assertIn(line, release)
        self.assertNotIn(" ref:", release)
        self.assertIn("\npermissions:\n  contents: read\n\n", self.text)
        # A pull request into another branch would be tested against that branch, and GitHub doesn't test it again when it moves to main.
        self.assertIn("on:\n  pull_request:\n    branches: [main]\n  push:\n    branches: [main]\n", self.text)

    def test_a_later_merge_cannot_cancel_a_release(self):
        """GitHub keeps only the newest waiting run of a group, so each commit on main needs its own."""
        self.assertIn("\n  group: bevm-${{ github.workflow }}-${{ github.ref == 'refs/heads/main' && github.sha || github.ref }}\n", self.text)
        self.assertIn("\n  cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}\n", self.text)


if __name__ == "__main__":
    unittest.main()
