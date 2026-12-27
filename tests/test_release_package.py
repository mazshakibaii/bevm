"""tools/release/package.py must pack only a clean commit with its own whole, strict verification.

Everything here is invented: a small repository, a 14,664-row corpus manifest, rows and ELF headers. The strict
check is the real evidence/sprint/replay.sh. Nothing here is an engine result.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLOOD = ["bevm-frame", "bevm-tx", "eth-trie", "eth-tx"]
CLASSES = ["test_vm_random.Random", "test_vm_flow.Flow"]
TESTS = {"bloodTests": {"vm": 9, "native": 9, "release": 9}, "cargoTests": 2,
         "pythonTests": {"found": 5, "passed": 4, "required": dict.fromkeys(CLASSES, 2), "notRun": {"test_bench.Contract.test_a": "no binary"}}}
STEPS = "[128 s] all checks hold: 14664 corpus, 94 transactions, 20 sample, 2 controls, 235 frames\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lines(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


def git(repo, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}
    return subprocess.run(["git", "-C", repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args],
                          env=env, check=True, capture_output=True, text=True).stdout.strip()


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.base)
        repo, prepared, run = cls.base / "repo", cls.base / "prepared", cls.base / "verified/replay"
        for name in ("tools/release/package.py", "evidence/sprint/replay.sh", "evidence/transactions/results.jsonl",
                     "docs/dependencies.md", "adapters/precompile/Cargo.lock"):
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, repo / name)
        corpus = [{"key": sha(b"key%d" % n), "caseId": f"{n:016x}", "expect": "accepted" if n < 13849 else "invalid",
                   "id": f"invented {n}"} for n in range(14664)]
        (prepared / "corpus29").mkdir(parents=True)
        (prepared / "corpus29/manifest.jsonl").write_text(lines(corpus))
        pins = {"inputs.jsonl": "1" * 64, "oracle.jsonl": "2" * 64, "manifest.jsonl": sha(lines(corpus).encode())}
        (repo / "evidence/osaka-corpus").mkdir()
        (repo / "evidence/osaka-corpus/summary.json").write_text(json.dumps({"sha256": pins, "revm": {"nonPasses": [
            {"key": r["key"], "caseId": r["caseId"], "status": "fail"} for r in corpus[:3]]}}))
        elf = b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x03\x00\x3e\x00" + bytes(44)
        (repo / "tools/release/tests.json").write_text(json.dumps({"required": CLASSES, "optional": {"test_bench.Contract": "no binary"}}))
        (repo / "evidence/release-readiness").mkdir()
        (repo / "evidence/release-readiness/engine.sha256").write_text(
            "# Invented\n" + "".join(f"{sha(elf + n.encode())}  {n}\n" for n in BLOOD))
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "Invented")
        cls.head = git(repo, "rev-parse", "HEAD")

        rows = [{"key": r["key"], "caseId": r["caseId"], "status": "pass"} for r in corpus]
        full = lines(rows).encode()
        (run / "bin").mkdir(parents=True)
        (run / "full.jsonl").write_bytes(full)
        (run / "full.json").write_text(json.dumps({
            "manifestCases": 14664, "selected": 14664, "status": {"pass": 14664}, "class": {}, "faults": [],
            "expect": {"accepted": {"pass": 13849}, "invalid": {"pass": 815}}, "unreproducedFaults": 0,
            "sha256": {**{k.split(".")[0]: v for k, v in pins.items()}, "results": sha(full)}}))
        (run / "bridge.jsonl").write_text(lines([{"requests": {f"0x{n:040x}": 1 for n in [*range(1, 18), 256]}}]))
        shutil.copy(ROOT / "evidence/transactions/results.jsonl", run / "transactions.jsonl")
        (run / "sample.jsonl").write_text(lines(rows[:20]))
        for name, case, why in (("wrong-gas", 4, "gas-used"), ("wrong-reason", 5, "wrong-exception")):
            (run / f"{name}.jsonl").write_text(lines(
                {**r, "status": "fail", "class": why} if n == case else r for n, r in enumerate(rows[:20])))
        (run / "toolchain.txt").write_text(
            f"{cls.head}\nblood 0.0.22 (#22a8a91f, store vintage #97d9c993)\nUbuntu clang version 18.1.3 (1ubuntu1)\n"
            "rustc 1.97.1 (8bab26f4f 2026-07-14)\nPython 3.12.3\nLinux 7.0.0-44-generic x86_64\n")
        (run / "steps.log").write_text("[0 s] build\n[124 s] full corpus exit 0\n" + STEPS)
        for name in [*BLOOD, "native-precompile"]:
            (run / "bin" / name).write_bytes(elf + name.encode())
        cls.seal_run(run, cls.head)

    @staticmethod
    def seal_run(run, head):
        """Write the digest lists and summary as replay.sh and verify.sh do, so that a later check has to catch the change."""
        (run / "binaries.sha256").write_text("".join(
            f"{sha((run / 'bin' / n).read_bytes())}  {n}\n" for n in [*BLOOD, "native-precompile"])
            + f"{'3' * 64}  revm-frame (prebuilt)\n")
        (run / "results.sha256").write_text("".join(
            f"{sha((run / n).read_bytes())}  {n}\n"
            for n in ("full.jsonl", "full.json", "bridge.jsonl", "transactions.jsonl", "sample.jsonl")))
        listed = lambda name: {n: d for d, n in (x.split("  ", 1) for x in (run / name).read_text().splitlines())}
        (run.parent / "summary.json").write_text(json.dumps({
            "commit": head, "binaries": listed("binaries.sha256"), "results": listed("results.sha256"), **TESTS}))

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def tool(self, *args, repo=None):
        done = subprocess.run([sys.executable, "-I", "-B", (repo or self.base / "repo") / "tools/release/package.py", *args],
                              capture_output=True, text=True, cwd=self.tmp)
        return done.returncode, done.stdout + done.stderr

    def build(self, name="out", run=None, repo=None):
        return self.tool("build", "--verified", (run or self.base / "verified/replay").parent, "--prepared", self.base / "prepared",
                         "--out", self.tmp / name, repo=repo)

    def refused(self, result, why, name="out"):
        self.assertEqual(result[0], 1, result[1])
        self.assertIn("REFUSED", result[1])
        self.assertIn(why, result[1])
        self.assertFalse((self.tmp / name).exists())
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith(".")], [])

    def copy(self, what):
        target = self.tmp / f"copy-{len(os.listdir(self.tmp))}"
        shutil.copytree(self.base / what, target)
        return target


class Build(Package):
    def test_candidate_is_complete_private_and_reproducible(self):
        code, text = self.build("a")
        self.assertEqual(code, 0, text)
        seal = text.split("SEAL ")[1].split()[0]
        again, more = self.build("b")
        self.assertEqual((again, more.split("SEAL ")[1].split()[0]), (0, seal))
        a, b = self.tmp / "a", self.tmp / "b"
        names = sorted(str(p.relative_to(a)) for p in a.rglob("*") if p.is_file())
        self.assertEqual(names, sorted(str(p.relative_to(b)) for p in b.rglob("*") if p.is_file()))
        for name in names:
            self.assertEqual((a / name).read_bytes(), (b / name).read_bytes(), name)
        for p in [a, *a.rglob("*")]:
            self.assertEqual(stat.S_IMODE(p.stat().st_mode) & 0o077, 0, p)
        with tarfile.open(a / "source.tar") as tar:
            packed = {m.name.split("/", 1)[1] for m in tar if m.isfile()}
        self.assertEqual(packed, set(git(self.base / "repo", "ls-files").splitlines()))
        manifest = json.loads((a / "MANIFEST.json").read_text())
        self.assertEqual(manifest["source"]["commit"], self.head)
        self.assertEqual(manifest["status"], "EXPERIMENTAL")
        self.assertNotIn("gates", manifest)
        self.assertIn("synthetic data", (a / "README.txt").read_text())
        self.assertIn("docs/dependencies.md in source.tar", manifest["licences"])
        self.assertIn("docs/dependencies.md", packed)
        self.assertEqual(sorted(manifest["binaries"]), sorted([*BLOOD, "native-precompile"]))
        # Independent check with coreutils, as the guide tells a recipient to do.
        subprocess.run(["sha256sum", "--check", "--strict", "--quiet", "SHA256SUMS"], cwd=a, check=True)
        self.assertEqual(sha((a / "SHA256SUMS").read_bytes()), seal)
        code, text = self.tool("verify", a, "--seal", seal)
        self.assertEqual(code, 0, text)


class Checkout(Package):
    def test_changed_checkouts_are_refused(self):
        def untracked(repo): (repo / "note").write_text("x")
        def modified(repo): (repo / "evidence/sprint/replay.sh").write_text("exit 0\n")
        def hidden(repo):
            git(repo, "update-index", "--assume-unchanged", "evidence/sprint/replay.sh")
            modified(repo)
        for change, why in ((untracked, "not clean"), (modified, "not clean"), (hidden, "hidden")):
            with self.subTest(change.__name__):
                repo = self.copy("repo")
                change(repo)
                self.refused(self.build(repo=repo), why)

    def test_replay_of_another_commit_is_stale(self):
        repo = self.copy("repo")
        git(repo, "commit", "-q", "--allow-empty", "-m", "Later")
        self.refused(self.build(repo=repo), "commit")

    def test_output_must_be_new_and_outside_the_checkout(self):
        (self.tmp / "taken").mkdir()
        self.assertEqual(self.build("taken")[0], 1)
        self.assertEqual(os.listdir(self.tmp / "taken"), [])
        repo = self.copy("repo")
        self.refused(self.tool("build", "--verified", self.base / "verified", "--prepared", self.base / "prepared",
                               "--out", repo / "candidate", repo=repo), "outside")


class Replay(Package):
    def test_bad_replays_are_refused(self):
        def edit(name, old, new):
            def change(run):
                text = (run / name).read_text()
                self.assertIn(old, text)
                (run / name).write_text(text.replace(old, new, 1))
            return change
        def missing(run): (run / "transactions.jsonl").unlink()
        def extra(run): (run / "bin/other").write_bytes(b"x")
        def link(run):
            (run / "bin/eth-tx").rename(run / "moved")
            (run / "bin/eth-tx").symlink_to(run / "moved")
        def patched(run): (run / "bin/bevm-tx").write_bytes((run / "bin/bevm-tx").read_bytes() + b"x")
        def script(run): (run / "bin/bevm-tx").write_text("#!/bin/sh\n")
        cases = [
            ("missing file", missing, False, "transactions.jsonl"),
            ("extra binary", extra, False, "bin"),
            ("symlink", link, False, "eth-tx"),
            ("patched binary", patched, False, "digest"),
            ("not an x86-64 ELF", script, True, "ELF"),
            ("rows changed after the run", edit("full.jsonl", '"pass"', '"fail"'), False, "digest"),
            ("failed case, digests redone", edit("full.jsonl", '"pass"', '"fail"'), True, "strict"),
            ("failed transaction, digests redone", edit("transactions.jsonl", '"pass"', '"fail"'), True, "transactions"),
            ("failed sample, digests redone", edit("sample.jsonl", '"pass"', '"fail"'), True, "sample"),
            ("control that did not fail", edit("wrong-gas.jsonl", '"fail"', '"pass"'), False, "wrong-gas"),
            ("stopped early", edit("steps.log", STEPS, ""), False, "steps.log"),
            ("corpora of an earlier commit", edit("steps.log", STEPS, f"[9 s] all other checks hold. Both corpora are reused from {self.head}\n"),
             False, "steps.log"),
            ("other compiler", edit("toolchain.txt", "22a8a91f", "00000000"), False, "toolchain"),
        ]
        for name, change, reseal, why in cases:
            with self.subTest(name):
                run = self.copy("verified") / "replay"
                change(run)
                if reseal:
                    self.seal_run(run, self.head)
                self.refused(self.build(run=run), why)

    def test_a_replay_without_its_own_whole_verification_is_refused(self):
        def edit(**change):
            def apply(path): path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
            return apply
        def python(**change):
            return edit(pythonTests={**TESTS["pythonTests"], **change})
        def drop(name):
            def apply(path): path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != name}))
            return apply
        for name, change, why in (
                ("no summary", Path.unlink, "summary.json"),
                ("other commit", edit(commit="0" * 40), "another commit"),
                ("other binaries", edit(binaries={}), "another replay"),
                ("other results", edit(results={}), "another replay"),
                ("no commit", drop("commit"), "commit"),
                ("no Blood counts", edit(bloodTests={}), "Blood tests"),
                ("an engine left out", edit(bloodTests={"vm": 9, "native": 9}), "Blood tests"),
                ("another engine", edit(bloodTests={"vm": 9, "native": 9, "release": 9, "debug": 9}), "Blood tests"),
                ("no Blood test ran", edit(bloodTests={"vm": 9, "native": 0, "release": 9}), "Blood tests"),
                ("a count that is no number", edit(bloodTests={"vm": 9, "native": True, "release": 9}), "Blood tests"),
                ("engines that ran other tests", edit(bloodTests={"vm": 9, "native": 8, "release": 9}), "Blood tests"),
                ("no Blood entry", drop("bloodTests"), "bloodTests"),
                ("no Cargo test ran", edit(cargoTests=0), "Cargo tests"),
                ("no Python entry", drop("pythonTests"), "pythonTests"),
                ("no required classes", python(required={}), "required Python"),
                ("a required class left out", python(required={CLASSES[0]: 2}), "required Python"),
                ("a required class did not run", python(required={**dict.fromkeys(CLASSES, 2), CLASSES[1]: 0}), "required Python"),
                ("a class that is not required", python(required={**dict.fromkeys(CLASSES, 2), "test_x.Other": 2}), "required Python"),
                ("no required entry", edit(pythonTests={"found": 5, "passed": 4, "notRun": {}}), "required"),
                ("a test is missing from the totals", python(passed=3), "Python totals"),
                ("a skip that the policy does not allow", python(notRun={"test_vm_flow.Flow.test_a": "x"}), "Python totals")):
            with self.subTest(name):
                verified = self.copy("verified")
                change(verified / "summary.json")
                self.refused(self.build(run=verified / "replay"), why)

    def test_a_policy_that_requires_nothing_is_refused(self):
        repo, run = self.copy("repo"), self.copy("verified") / "replay"
        (repo / "tools/release/tests.json").write_text(json.dumps({"required": [], "optional": {}}))
        git(repo, "commit", "-qam", "Nothing required")
        head = git(repo, "rev-parse", "HEAD")
        (run / "toolchain.txt").write_text((run / "toolchain.txt").read_text().replace(self.head, head))
        self.seal_run(run, head)
        summary = json.loads((run.parent / "summary.json").read_text())
        summary["pythonTests"] = {"found": 0, "passed": 0, "required": {}, "notRun": {}}
        (run.parent / "summary.json").write_text(json.dumps(summary))
        self.refused(self.build(run=run, repo=repo), "required Python")

    def test_release_notes_of_another_engine_are_refused(self):
        repo, run = self.copy("repo"), self.copy("verified") / "replay"
        record = repo / "evidence/release-readiness/engine.sha256"
        record.write_text(record.read_text().replace(sha((run / "bin/bevm-tx").read_bytes()), "0" * 64))
        git(repo, "commit", "-qam", "Stale record")
        head = git(repo, "rev-parse", "HEAD")
        (run / "toolchain.txt").write_text((run / "toolchain.txt").read_text().replace(self.head, head))
        self.seal_run(run, head)
        self.refused(self.build(run=run, repo=repo), "describe other binaries")


class Verify(Package):
    def test_only_known_status_labels_verify(self):
        code, text = self.build()
        self.assertEqual(code, 0, text)
        candidate = self.tmp / "out"
        record = candidate / "MANIFEST.json"
        sums = candidate / "SHA256SUMS"
        manifest = json.loads(record.read_text())
        for status, expected in (("UNAPPROVED RESEARCH PREVIEW", 0), ("PRODUCTION", 1)):
            with self.subTest(status=status):
                old = sha(record.read_bytes())
                manifest["status"] = status
                record.write_text(json.dumps(manifest))
                sums.write_text(sums.read_text().replace(old, sha(record.read_bytes())))
                code, text = self.tool("verify", candidate, "--seal", sha(sums.read_bytes()))
                self.assertEqual(code, expected, text)
                if expected:
                    self.assertIn("unknown package status", text)

    def test_tampered_candidates_are_refused(self):
        code, text = self.build("good")
        self.assertEqual(code, 0, text)
        seal = text.split("SEAL ")[1].split()[0]
        def patch(c): (c / "bin/eth-tx").write_bytes(b"x")
        def remove(c): (c / "README.txt").unlink()
        def add(c): (c / "bin/extra").write_text("x")
        def link(c):
            (c / "README.txt").unlink()
            (c / "README.txt").symlink_to("/dev/null")
        def reseal(c):
            patch(c)
            sums = (c / "SHA256SUMS").read_text().splitlines()
            (c / "SHA256SUMS").write_text("".join(
                (f"{sha(b'x')}  bin/eth-tx" if x.endswith("  bin/eth-tx") else x) + "\n" for x in sums))
        for change, why in ((patch, "bin/eth-tx"), (remove, "README.txt"), (add, "bin/extra"), (link, "README.txt"),
                            (reseal, "seal")):
            with self.subTest(change.__name__):
                candidate = self.tmp / change.__name__
                shutil.copytree(self.tmp / "good", candidate)
                change(candidate)
                code, text = self.tool("verify", candidate, "--seal", seal)
                self.assertEqual(code, 1, text)
                self.assertIn(why, text)


del Package  # Only its subclasses carry tests.

if __name__ == "__main__":
    unittest.main()
