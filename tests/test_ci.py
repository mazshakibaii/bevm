"""What decides whether CI must run the native verification, and the refusals that need no engine."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
WHEEL = re.compile(r"([a-z0-9-]+)==([0-9.]+) --hash=sha256:[0-9a-f]{64}")


def run(*command, cwd=ROOT, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run([str(c) for c in command], cwd=cwd, env={**clean, **env}, capture_output=True, text=True)


class Scope(unittest.TestCase):
    def scope(self, *paths, base="HEAD~1", head="HEAD", edit=None):
        with tempfile.TemporaryDirectory() as temp:
            def git(*args):
                done = run("git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args, cwd=temp,
                           GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
                self.assertEqual(done.returncode, 0, done.stderr)
            git("init", "-q")
            for name in ("core/a.blood", "docs/moved.md"):
                (Path(temp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(temp) / name).write_text("old\n")
            if edit:
                (Path(temp) / edit[0]).parent.mkdir(parents=True, exist_ok=True)
                (Path(temp) / edit[0]).write_text(edit[1])
            git("add", ".")
            git("commit", "-qm", "one")
            for name in paths:
                path = Path(temp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.unlink() if path.exists() else path.write_text("new\n")
            if edit:
                (Path(temp) / edit[0]).write_text(edit[2])
            git("add", "-A")
            git("commit", "-q", "--allow-empty", "-m", "two")
            return run("bash", ROOT / "tools/ci/scope.sh", base, head, cwd=temp).stdout

    def test_documents_alone_need_no_native_run(self):
        self.assertEqual(self.scope("README.md", "docs/adr/0009-x.md"), "native=false\n")

    def test_anything_else_does(self):
        for path in ("core/b.blood", "core/a.blood", "adapters/x.py", "tests/x.py", "tools/ci/scope.sh", ".github/workflows/boat.yml",
                     "standalone/block/cli.blood", "adapters/block/known.json", "evidence/block-corpus/summary.json",
                     "evidence/sprint/replay.sh", "evidence/osaka-corpus/summary.json", "docs/evil.md/run.sh", "docs/x.md.py", "workspace.blood", "discovery/queue.json"):
            with self.subTest(path):
                self.assertEqual(self.scope("README.md", path), "native=true\n")

    def test_the_site_and_the_example_need_no_native_run(self):
        """docs.yml and Vercel build the site, embed.sh runs the example, and the native scripts read neither."""
        for path in ("apps/docs/content/docs/api.mdx", "apps/docs/src/lib/shared.ts", "examples/embed/package.lock"):
            with self.subTest(path):
                self.assertEqual(self.scope("README.md", path), "native=false\n")
                self.assertEqual(self.scope(path, "core/a.blood"), "native=true\n")
        for path in ("apps/docs.py", "apps/other/a.ts", "examples/other/a.blood", "core/apps/docs/a.blood", "core/examples/embed/a.blood"):
            with self.subTest(path):
                self.assertEqual(self.scope(path), "native=true\n")
        for script in ("tools/release/verify.sh", "tools/release/standalone.sh", "tools/evm/prepare.sh", "evidence/sprint/replay.sh"):
            self.assertNotRegex((ROOT / script).read_text(), "apps/docs|examples/embed")

    def test_a_new_version_needs_no_native_run(self):
        name = "core/bevm/package.blood"
        old = 'Package {\n    name: "bevm"\n    version: "0.1.0"\n    caps: []\n}\n'
        new = old.replace("0.1.0", "0.1.1")
        notes = "docs/releases/v0.1.1.md"
        self.assertEqual(self.scope(notes, edit=(name, old, new)), "native=false\n")
        for what, text in (("another line", new.replace("[]", "[Env]")), ("a second version", new + '    version: "9.9.9"\n'),
                           ("not a version", old.replace("0.1.0", "$(id)")), ("no version", old.replace('    version: "0.1.0"\n', ""))):
            with self.subTest(what):
                self.assertEqual(self.scope(notes, edit=(name, old, text)), "native=true\n")
        self.assertEqual(self.scope(notes, "core/a.blood", edit=(name, old, new)), "native=true\n")
        self.assertEqual(self.scope(notes, edit=("core/eth_tx/package.blood", old, new)), "native=true\n")
        self.assertEqual(self.scope(notes, name), "native=true\n")  # The package file is new.

    def test_doubt_means_a_native_run(self):
        self.assertEqual(self.scope(), "native=true\n")  # Nothing changed.
        self.assertEqual(self.scope("README.md", base="absent"), "native=true\n")
        self.assertEqual(self.scope("README.md", base=""), "native=true\n")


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


class Pending(unittest.TestCase):
    """Which merges publish a version. A published tag must never move, so doubt must publish nothing."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q", "-b", "main")
        self.write("tools/release/pending.sh", (ROOT / "tools/release/pending.sh").read_text())
        self.version("0.1.0")
        self.commit()
        self.git("branch", "base")
        self.git("init", "-q", "--bare", ".git/origin.git")
        self.git("remote", "add", "origin", str(self.root / ".git/origin.git"))

    def git(self, *args):
        done = run("git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args, cwd=self.root,
                   GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.assertEqual(done.returncode, 0, done.stderr)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def version(self, value):
        self.write("core/bevm/package.blood", f'Package {{\n    name: "bevm"\n    version: "{value}"\n    caps: []\n}}\n')

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def merge(self, branch):
        self.git("merge", "-q", "--no-ff", "-m", "x", branch)

    def head(self):
        return run("git", "rev-parse", "HEAD", cwd=self.root).stdout.strip()

    def pending(self, base="base", commit=None):
        done = run("bash", self.root / "tools/release/pending.sh", base, self.head() if commit is None else commit, cwd=self.root)
        self.warning = done.stderr
        return done.stdout.strip() if done.returncode == 0 else "refused"

    def publish(self, before="base"):
        """Run the workflow's own step, with a `gh` that only prints what it was given."""
        release = (ROOT / ".github/workflows/boat.yml").read_text().split("\n  release:\n")[1]
        self.write(".git/bin/gh", "#!/usr/bin/env bash\nprintf '%s\\n' \"$@\"\n")
        (self.root / ".git/bin/gh").chmod(0o755)
        sha = self.head()
        done = run("bash", "-e", "-c", textwrap.dedent(release.split("        run: |\n")[1]), cwd=self.root, BEFORE=before,
                   GITHUB_SHA=sha, GITHUB_REPOSITORY="o/r", PATH=f"{self.root / '.git/bin'}:{os.environ['PATH']}")
        return done.returncode, done.stdout.splitlines(), sha

    def test_the_workflow_publishes_the_notes_on_the_merged_commit(self):
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.assertEqual(self.publish("HEAD")[:2], (0, ["Nothing to publish"]))
        self.git("switch", "-q", "-c", "side")
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.git("switch", "-q", "main")
        self.merge("side")
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        code, sent, sha = self.publish()
        self.assertEqual((code, sent), (0, ["api", "repos/o/r/releases", "-f", "tag_name=v0.1.0", "-f", f"target_commitish={sha}",
                                            "-f", "name=BEVM v0.1.0", "-F", "body=@docs/releases/v0.1.0.md", "--jq", ".html_url"]))
        self.assertNotEqual(self.publish("absent")[0], 0)

    def test_notes_that_changed_on_main_stop_a_running_release(self):
        """The owner may call a release off, or correct its notes, while its run is still verifying."""
        self.git("switch", "-q", "-c", "side")
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.git("switch", "-q", "main")
        self.merge("side")
        self.git("branch", "release")
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        self.assertEqual(self.publish()[0], 0, "it publishes until the notes change")
        for change in (lambda path: path.write_text("Corrected.\n"), Path.unlink):
            change(self.root / "docs/releases/v0.1.0.md")
            self.commit()
            self.git("push", "-q", "origin", "HEAD:refs/heads/main")
            self.git("switch", "-q", "release")
            code, sent, _ = self.publish()
            self.assertNotEqual(code, 0)
            self.assertNotIn("api", sent)
            self.git("switch", "-q", "main")

    def test_a_merge_that_main_overtook_publishes_nothing(self):
        """Its check before the merge, and the owner's yes, were for other code or another version."""
        for name, change in (("version", lambda: self.version("0.2.0")), ("code", lambda: self.write("core/x.blood", "x\n"))):
            with self.subTest(name):
                self.git("switch", "-q", "-C", "notes", "base")
                if name == "code":
                    self.version("0.2.0")
                self.write("docs/releases/v0.2.0.md", "Second.\n")
                self.commit()
                self.assertEqual(self.pending(), "v0.2.0" if name == "code" else "")
                self.git("switch", "-q", "-C", "other", "base")
                change()
                self.commit()
                self.assertEqual(self.pending(), "")
                self.git("switch", "-q", "-C", "main", "base")
                self.merge("other")
                self.git("branch", "-f", "before")
                self.merge("notes")
                self.git("push", "-q", "-f", "origin", "HEAD:refs/heads/main")
                self.assertEqual(self.pending("before"), "v0.2.0")
                code, sent, _ = self.publish("before")
                self.assertNotEqual(code, 0)
                self.assertNotIn("api", sent)

    def test_only_a_merge_publishes(self):
        """A direct push, a squash or a rebase does not show what was checked."""
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")
        code, sent, _ = self.publish()
        self.assertNotEqual(code, 0)
        self.assertNotIn("api", sent)

    def test_it_judges_the_named_commit_from_any_checkout(self):
        """Agents merge by hash from a checkout that is on something else. Silence there must not read as clearance."""
        self.git("switch", "-q", "-c", "side")
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        release = self.head()
        self.git("switch", "-q", "main")
        self.assertEqual(self.pending(commit=release), "v0.1.0")
        self.assertEqual(self.pending(), "")
        self.assertIn(f"merging {self.head()[:7]} into base:", self.warning)
        for commit in ("", "HEAD", "side", release[:7], "f" * 40):
            with self.subTest(commit):
                self.assertEqual(self.pending(commit=commit), "refused")

    def test_only_the_commit_counts(self):
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.version("0.2.0")
        self.assertEqual(self.pending(), "v0.1.0", "an uncommitted version")
        self.git("checkout", "-q", ".")
        (self.root / "docs/releases/v0.1.0.md").unlink()
        self.assertEqual(self.pending(), "v0.1.0", "notes deleted but not committed")

    def test_new_or_changed_notes_for_this_version_publish_it_once(self):
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.assertEqual(self.pending(), "v0.1.0")
        self.assertEqual(self.pending("HEAD"), "", "the merge after it")
        self.git("push", "-q", "origin", "HEAD:refs/heads/v0.1.0")
        self.assertEqual(self.pending(), "v0.1.0", "a branch is not a tag")
        self.git("tag", "v0.1.0")
        self.assertEqual(self.pending(), "v0.1.0", "a tag that only this clone has is not published")
        self.git("push", "-q", "origin", "refs/tags/v0.1.0")
        self.git("tag", "-d", "v0.1.0")
        self.assertEqual(self.pending(), "", "already published, though this clone lacks the tag")
        self.assertIn("already published", self.warning)

    def test_other_merges_publish_nothing(self):
        self.version("0.2.0")
        self.commit()
        self.assertEqual(self.pending(), "", "a version without notes")
        self.write("docs/releases/v0.1.0.md", "Another version.\n")
        self.commit()
        self.assertEqual(self.pending(), "", "notes for another version")
        self.assertIn("not those of v0.2.0", self.warning)
        self.write("docs/releases/v0.2.0.md", "Second.\n")
        self.commit()
        self.git("branch", "noted")
        self.write("docs/releases/v0.1.0.md", "Mended.\n")
        self.commit()
        self.assertEqual(self.pending("noted"), "", "this version waits, but only another one's notes changed")
        (self.root / "docs/releases/v0.2.0.md").unlink()
        self.commit()
        self.assertEqual(self.pending("noted"), "", "notes removed")
        self.assertEqual(self.pending("0" * 40), "", "GitHub's name for a branch that is new")

    def test_doubt_is_refused(self):
        self.assertEqual(self.pending(""), "refused")
        self.assertEqual(self.pending("absent"), "refused")
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        for value in ("0.1", "0.1.0-rc1", "v0.1.0", "../x", ""):
            with self.subTest(value):
                self.version(value)
                self.commit()
                self.assertEqual(self.pending(), "refused")
        self.version("0.1.0")
        self.commit()
        self.assertEqual(self.pending(), "v0.1.0")
        self.git("remote", "set-url", "origin", str(self.root / "absent.git"))
        self.assertEqual(self.pending(), "refused", "GitHub does not answer")

    def test_notes_on_an_old_branch_are_refused(self):
        """Otherwise the merge could publish a version or notes that nobody saw."""
        self.git("switch", "-q", "-c", "side")
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.git("switch", "-q", "base")
        self.commit()
        self.git("switch", "-q", "side")
        self.assertEqual(self.pending(), "refused")


class Merged(unittest.TestCase):
    """Which pushes to main may skip the native run: a merge whose own pull request verified exactly these files."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q", "-b", "main")
        for name in ("tools/ci/merged.sh", "tools/release/pending.sh"):
            self.write(name, (ROOT / name).read_text())
        self.write("core/bevm/package.blood", 'Package {\n    name: "bevm"\n    version: "0.1.0"\n}\n')
        self.commit()
        self.git("init", "-q", "--bare", ".git/origin.git")
        self.git("remote", "add", "origin", str(self.root / ".git/origin.git"))
        # A GitHub that knows the results of the commits the test names, and fails for any other.
        self.write(".git/bin/gh", '''#!/usr/bin/env bash
sha=${2#repos/o/r/commits/}
[[ $sha == *"/check-runs?check_name=release%20gate&per_page=100" ]] || exit 1
jq -er --arg sha "${sha%%/*}" '.[$sha] // empty' <<< "$ANSWERS" | jq -r "$4"
''')
        (self.root / ".git/bin/gh").chmod(0o755)
        self.git("branch", "before")
        self.git("switch", "-q", "-c", "side")
        self.write("core/a.blood", "new\n")
        self.commit()

    def git(self, *args):
        done = run("git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args, cwd=self.root,
                   GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "x")

    def merge(self):
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "x", "side")

    def merged(self, *gates, before="before", known="side", app="github-actions", main=("success",)):
        """`gates` are the results for the pull request's commit, and `main` those for the commit that it merged into."""
        answers = {self.git("rev-parse", name): {"check_runs": [{"app": {"slug": app}, "conclusion": g} for g in found]}
                   for name, found in ((before, main), (known, gates))}
        done = run("bash", self.root / "tools/ci/merged.sh", self.git("rev-parse", before), self.git("rev-parse", "HEAD"), cwd=self.root,
                   ANSWERS=json.dumps(answers), GITHUB_REPOSITORY="o/r",
                   PATH=f"{self.root / '.git/bin'}:{os.environ['PATH']}")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_a_merge_that_its_pull_request_verified_is_not_verified_again(self):
        self.merge()
        self.assertEqual(self.merged("success"), "native=false\n")

    def test_the_gate_of_the_pull_request_must_have_passed(self):
        self.merge()
        for gates in ((), ("failure",), ("cancelled",), (None,), ("skipped",), ("success", "failure")):
            with self.subTest(gates):
                self.assertEqual(self.merged(*gates), "native=true\n")
        self.assertEqual(self.merged("success", app="someone-else"), "native=true\n")
        self.assertEqual(self.merged("success", known="main"), "native=true\n", "GitHub does not know the commit")

    def test_main_must_have_passed_before_the_merge(self):
        """Otherwise a pull request that skipped the native run would hide that main failed, or is still being tested."""
        self.merge()
        for main in ((), ("failure",), ("cancelled",), (None,)):
            with self.subTest(main):
                self.assertEqual(self.merged("success", main=main), "native=true\n")

    def test_a_release_is_always_verified(self):
        self.write("docs/releases/v0.1.0.md", "First.\n")
        self.commit()
        self.merge()
        self.assertEqual(self.merged("success"), "native=true\n")
        self.git("remote", "set-url", "origin", str(self.root / "absent.git"))
        self.assertEqual(self.merged("success"), "native=true\n", "doubt about a release")

    def test_files_that_no_pull_request_verified_are(self):
        self.git("switch", "-q", "main")
        self.write("core/b.blood", "other\n")
        self.commit()
        self.assertEqual(self.merged("success", known="main"), "native=true\n", "a direct push")
        self.git("branch", "-f", "before")
        self.merge()
        self.assertEqual(self.merged("success"), "native=true\n", "main moved on after the pull request was verified")

    def test_a_merge_with_its_own_changes_is_verified(self):
        self.merge()
        self.write("core/a.blood", "changed in the merge\n")
        self.git("commit", "-qa", "--amend", "--no-edit")
        self.assertEqual(self.merged("success"), "native=true\n")

    def test_two_merges_in_one_push_are_verified(self):
        self.merge()
        self.git("switch", "-q", "side")
        self.git("merge", "-q", "--ff-only", "main")
        self.write("core/c.blood", "new\n")
        self.commit()
        self.merge()
        self.assertEqual(self.merged("success", before="before"), "native=true\n")
        self.assertEqual(self.merged("success", before="HEAD^1"), "native=false\n")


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
