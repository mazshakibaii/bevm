"""What decides whether CI must run the native verification, and the refusals that need no engine."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WHEEL = re.compile(r"([a-z0-9-]+)==([0-9.]+) --hash=sha256:[0-9a-f]{64}")


def run(*command, cwd=ROOT, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run([str(c) for c in command], cwd=cwd, env={**clean, **env}, capture_output=True, text=True)


class Scope(unittest.TestCase):
    def scope(self, *paths, base="HEAD~1", head="HEAD"):
        with tempfile.TemporaryDirectory() as temp:
            def git(*args):
                done = run("git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args, cwd=temp,
                           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
                self.assertEqual(done.returncode, 0, done.stderr)
            git("init", "-q")
            for name in ("core/a.blood", "docs/moved.md"):
                (Path(temp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(temp) / name).write_text("old\n")
            git("add", ".")
            git("commit", "-qm", "one")
            for name in paths:
                path = Path(temp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.unlink() if path.exists() else path.write_text("new\n")
            git("add", "-A")
            git("commit", "-q", "--allow-empty", "-m", "two")
            return run("bash", ROOT / "tools/ci/scope.sh", base, head, cwd=temp).stdout

    def test_documents_alone_need_no_native_run(self):
        self.assertEqual(self.scope("README.md", "docs/adr/0009-x.md"), "native=false\n")

    def test_anything_else_does(self):
        for path in ("core/b.blood", "core/a.blood", "adapters/x.py", "tests/x.py", "tools/ci/scope.sh", ".github/workflows/boat.yml",
                     "evidence/sprint/replay.sh", "evidence/osaka-corpus/summary.json", "docs/evil.md/run.sh", "docs/x.md.py", "workspace.blood", "discovery/queue.json"):
            with self.subTest(path):
                self.assertEqual(self.scope("README.md", path), "native=true\n")

    def test_doubt_means_a_native_run(self):
        self.assertEqual(self.scope(), "native=true\n")  # Nothing changed.
        self.assertEqual(self.scope("README.md", base="absent"), "native=true\n")
        self.assertEqual(self.scope("README.md", base=""), "native=true\n")


class Untagged(unittest.TestCase):
    def untagged(self, version, tags=(), remote=None):
        with tempfile.TemporaryDirectory() as temp:
            package = Path(temp) / "core/bevm/package.blood"
            package.parent.mkdir(parents=True)
            package.write_text(f'Package {{\n    name: "bevm"\n    version: "{version}"\n}}\n')
            for args in (["init", "-q"], ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "one"],
                         *(["tag", tag] for tag in tags)):
                done = run("git", *args, cwd=temp, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
                self.assertEqual(done.returncode, 0, done.stderr)
            return run("bash", ROOT / "tools/release/untagged.sh", remote or temp, cwd=temp)

    def test_a_version_without_its_tag_is_named(self):
        self.assertEqual(self.untagged("0.2.0", ["v0.1.0", "v0.2.0-rc", "x/v0.2.0"]).stdout, "tag=v0.2.0\n")

    def test_a_version_with_its_tag_is_not(self):
        self.assertEqual(self.untagged("0.2.0", ["v0.2.0"]).stdout, "tag=\n")

    def test_doubt_names_nothing_and_fails(self):
        for version, remote in (("", None), ("0.2", None), ("0.2.0; id", None), ("0.2.0", "/absent")):
            with self.subTest(version, remote=remote):
                done = self.untagged(version, remote=remote)
                self.assertNotEqual(done.returncode, 0)
                self.assertEqual(done.stdout, "")


class Refusals(unittest.TestCase):
    def test_quick_checks_refuse_a_path_that_leads_nowhere(self):
        done = run("bash", ROOT / "tools/ci/verify.sh", BEVM_FRAME="/absent/bevm-frame")
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertIn("BEVM_FRAME=/absent/bevm-frame", done.stderr)
        self.assertNotIn("Ran ", done.stderr)

    def test_offline_verification_refuses_a_toolchain_download(self):
        with tempfile.TemporaryDirectory() as temp:
            done = run("bash", ROOT / "tools/release/verify.sh", Path(temp) / "out", "--offline", "--pin-linker")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("--pin-linker requires a download", done.stderr)
            self.assertEqual(os.listdir(temp), [])

    def test_the_release_check_refuses_before_it_builds(self):
        script = ROOT / "tools/release/verify.sh"
        with tempfile.TemporaryDirectory() as temp:
            for args, why in (([], "Usage"), ([temp], "exists"), ([ROOT / "new"], "outside"), ([Path(temp) / "x", "--fast"], "Usage")):
                with self.subTest(args):
                    done = run("bash", script, *args)
                    self.assertNotEqual(done.returncode, 0)
                    self.assertIn(why, done.stderr)
            self.assertEqual(os.listdir(temp), [])


class Environment(unittest.TestCase):
    def test_only_listed_settings_of_the_caller_reach_a_verification(self):
        """Left-over settings must not choose what is built or tested, whether or not anyone thought of them."""
        planted = dict.fromkeys(("BEVM_FRAME", "REVM_FRAME", "BASE", "RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC", "CARGO_BUILD_TARGET",
                                 "CARGO_PROFILE_RELEASE_LTO", "CARGO_ENCODED_RUSTFLAGS", "CARGO_TARGET_DIR", "BLOOD_CPU", "BLOOD_STD_STORE",
                                 "LD_PRELOAD_X", "PYTHONPATH", "GIT_DIR", "S", "S05_PAIRS", "A_NEW_SETTING"), "planted")
        kept = {"CARGO_HOME": "/kept/cargo", "RUSTUP_TOOLCHAIN": "kept", "BLOOD_LIBLLVM": "/kept/llvm", "https_proxy": "kept"}
        done = run("bash", "-c", 'function cargo() { :; }; export -f cargo; exec bash -c \'. "$0"; env; type -t cargo\' "$0"',
                   ROOT / "tools/release/clean-env.sh", **planted, **kept)
        self.assertNotIn("planted", done.stdout, done.stderr)
        for name, value in {**kept, "HOME": os.environ["HOME"], "PATH": os.environ["PATH"]}.items():
            self.assertIn(f"{name}={value}\n", done.stdout)
        self.assertNotIn("function", done.stdout)
        self.assertIn(". tools/release/clean-env.sh", (ROOT / "tools/release/verify.sh").read_text())


class Wheels(unittest.TestCase):
    """Every Python package that the replay installs has one digest and the version of the reviewed list."""

    def test_locks(self):
        def versions(name):
            return dict(re.sub(r"\[.*\]", "", x).split("==") for x in (ROOT / name).read_text().split() if "==" in x)
        shared, tx = versions("experiments/dvp/requirements.txt"), versions("adapters/tx/requirements.txt")
        for name, want in (("stateenv", shared), ("txenv", {**shared, **tx})):
            rows = [x for x in (ROOT / f"tools/evm/{name}.txt").read_text().splitlines() if not x.startswith("#")]
            got = [WHEEL.fullmatch(x) for x in rows]
            self.assertTrue(rows and all(got), rows)
            self.assertEqual(len({m[1] for m in got}), len(rows))
            for m in got:
                self.assertEqual(want.get(m[1]), m[2], f"{name}: {m[1]}")
        self.assertLessEqual(set(tx), {m[1] for m in got})


if __name__ == "__main__":
    unittest.main()
