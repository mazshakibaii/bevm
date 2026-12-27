"""What decides whether CI must run the native verification, and the refusals that need no engine."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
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
                     "standalone/block/cli.blood", "adapters/block/score.py", "evidence/block-corpus/summary.json",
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
            for args, why in (([], "Usage"), ([temp], "exists"), ([ROOT / "new"], "outside"), ([Path(temp) / "x", "--fast"], "Usage"),
                              ([Path(temp) / "x", "--build-only", "--expect", script], "tests nothing"),
                              ([Path(temp) / "x", "--build-only", "--reuse", "HEAD"], "tests nothing")):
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


class Gates(unittest.TestCase):
    """A repository with a branch to merge, and a GitHub that knows which commits passed the gate."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q", "-b", "main")
        for name in ("tools/ci/merged.sh", "tools/ci/passed.sh", "tools/release/pending.sh"):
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


class Merged(Gates):
    """Which pushes to main may skip the native run: a merge whose own pull request verified exactly these files."""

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


class Plan(Gates):
    """What a pull request runs. GitHub checks it out as a merge of its branch into main, which `head` makes."""
    ALL = "tools/ci/verify.sh tools/blood/check.sh tools/ci/embed.sh"

    def setUp(self):
        super().setUp()
        for name in ("plan.sh", "scope.sh"):
            self.write(f"tools/ci/{name}", (ROOT / "tools/ci" / name).read_text())
        self.commit()
        self.git("branch", "-f", "before")
        self.git("branch", "-f", "main")

    def plan(self, **gates):
        """`gates` has the results of `main` and of `pushed`, the commit that the branch had before its last push, by branch name."""
        known = {self.git("rev-parse", name): {"check_runs": [{"app": {"slug": "github-actions"}, "conclusion": g} for g in found]}
                 for name, found in gates.items()}
        self.git("switch", "-q", "--detach", "main")
        self.git("merge", "-q", "--no-ff", "-m", "x", "side")
        done = run("bash", self.root / "tools/ci/plan.sh", "HEAD^1", "HEAD", cwd=self.root,
                   ANSWERS=json.dumps(known), GITHUB_REPOSITORY="o/r", PATH=f"{self.root / '.git/bin'}:{os.environ['PATH']}")
        self.git("switch", "-q", "side")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = dict(line.split("=", 1) for line in done.stdout.splitlines())
        self.assertEqual(list(rows), ["native", "reuse", "quick"])
        return rows["native"], rows["reuse"], " ".join(json.loads(rows["quick"]))

    def push(self, *paths):
        """The branch as it was gets the name `pushed`, and a new commit changes `paths`."""
        self.git("branch", "-f", "pushed")
        for path in paths:
            self.write(path, f"{self.git('rev-parse', 'HEAD')}\n")
        self.commit()

    def test_a_first_push_is_compared_with_main(self):
        self.push("core/a.blood")
        main = self.git("rev-parse", "main")
        self.assertEqual(self.plan(main=["success"]), ("true", main, self.ALL))
        self.assertEqual(self.plan(main=["failure"]), ("true", "", self.ALL))
        self.assertEqual(self.plan(), ("true", "", self.ALL))

    def test_a_later_push_is_compared_with_the_last_one_that_passed(self):
        self.push("core/a.blood")
        self.push("evidence/x/report.md", "apps/docs/a.mdx")
        self.assertEqual(self.plan(main=["success"], pushed=["success"]),
                         ("false", self.git("rev-parse", "pushed"), "tools/ci/verify.sh"))
        self.push("tests/a.py")
        self.assertEqual(self.plan(main=["success"], pushed=["success"]),
                         ("true", self.git("rev-parse", "pushed"), self.ALL))

    def test_a_push_that_proves_nothing_is_ignored(self):
        self.push("core/a.blood")
        self.push("README.md")
        main = self.git("rev-parse", "main")
        for gates in ((), ("failure",), ("cancelled",), (None,), ("skipped",), ("success", "failure")):
            with self.subTest(gates):
                self.assertEqual(self.plan(main=["success"], pushed=gates), ("true", main, self.ALL))
        # Its gate can have skipped the native run because main was the same, and main has not passed.
        self.assertEqual(self.plan(main=["failure"], pushed=["success"]), ("true", "", self.ALL))
        self.assertEqual(self.plan(pushed=["success"]), ("true", "", self.ALL))

    def test_main_moved_on_since_the_last_push(self):
        self.push("core/a.blood")
        self.push("README.md")
        self.git("switch", "-q", "main")
        self.write("core/b.blood", "other\n")
        self.commit()
        self.git("switch", "-q", "side")
        main = self.git("rev-parse", "main")
        self.assertEqual(self.plan(main=["success"], pushed=["success"]), ("true", main, self.ALL))

    def test_a_cancelled_push_in_between(self):
        self.push("core/a.blood")
        self.push("core/b.blood")
        self.git("branch", "-f", "good", "pushed")
        self.push("README.md")
        good = self.git("rev-parse", "good")
        self.assertEqual(self.plan(main=["success"], good=["success"], pushed=["cancelled"]), ("true", good, self.ALL))
        self.git("branch", "-f", "good", "pushed")
        self.push("docs/a.md")
        self.assertEqual(self.plan(main=["success"], good=["success"]), ("false", self.git("rev-parse", "good"), "tools/ci/verify.sh"))

    def test_the_commit_itself_is_no_proof(self):
        self.push("core/a.blood")
        self.git("branch", "-f", "tip")
        self.assertEqual(self.plan(main=["success"], tip=["success"]), ("true", self.git("rev-parse", "main"), self.ALL))

    def test_what_is_no_merge_of_a_branch_has_only_main(self):
        self.push("core/a.blood")
        answers = {self.git("rev-parse", n): {"check_runs": [{"app": {"slug": "github-actions"}, "conclusion": "success"}]} for n in ("main", "pushed")}
        for head in ("side", "absent", "--help", "$(id)"):
            with self.subTest(head):
                done = run("bash", ROOT / "tools/ci/plan.sh", "main", head, cwd=self.root, GITHUB_REPOSITORY="o/r",
                           PATH=f"{self.root / '.git/bin'}:{os.environ['PATH']}", ANSWERS=json.dumps(answers))
                self.assertEqual(done.stdout.splitlines()[:2], ["native=true", f"reuse={self.git('rev-parse', 'main')}"])

    def test_documents_alone_need_only_the_documents_checks(self):
        self.git("branch", "-f", "main")
        self.push("README.md", "apps/docs/content/a.mdx")
        self.assertEqual(self.plan(main=["success"])[::2], ("false", "tools/ci/verify.sh"))
        self.assertEqual(self.plan(main=["failure"])[::2], ("false", self.ALL))
        for path in ("examples/embed/main.blood", "docs/x.md.py", "core/bevm/package.blood", "apps/other/a.ts"):
            with self.subTest(path):
                self.git("branch", "-f", "main")
                self.push("README.md", path)
                self.assertEqual(self.plan(main=["success"])[2], self.ALL)


class Reuse(Gates):
    """When a replay takes the results of an earlier commit: only for the same engine and the same everything else that it reads."""
    ENGINE = "".join(f"{n * 64}  {name}\n" for n, name in zip("1234", ("bevm-frame", "bevm-tx", "eth-trie", "eth-tx")))

    def reusable(self, commit="main", built=None):
        text = (ROOT / "evidence/sprint/replay.sh").read_text()
        used = re.search(r"^used=.*$", text, re.M)[0]
        function = re.search(r"^reusable\(\) \{.*?^\}$", text, re.M | re.S)[0]
        (self.root / ".git/out").mkdir(exist_ok=True)
        (self.root / ".git/out/binaries.sha256").write_text((built or self.ENGINE) + f"{'5' * 64}  native-precompile\n{'6' * 64}  revm-frame (prebuilt)\n")
        return run("bash", "-c", f'set -euo pipefail\nout=.git/out\n{used}\n{function}\nif reusable "$1"; then echo yes; else echo no; fi', "_", commit,
                   cwd=self.root).stdout

    def setUp(self):
        super().setUp()
        self.write("evidence/release-readiness/engine.sha256", "# commit x\n" + self.ENGINE)
        for name in ("adapters/state/a.py", "adapters/block/a.py", "tests/a.py", "standalone/a.sh", "README.md"):
            self.write(name, "old\n")
        self.commit()
        self.git("branch", "-f", "main")

    def test_the_same_engine(self):
        self.assertEqual(self.reusable(), "yes\n")
        for path in ("core/a.blood", "adapters/block/a.py", "tests/a.py", "standalone/a.sh", "README.md", "adapters/state/README.md"):
            self.write(path, "changed\n")
        self.commit()
        self.assertEqual(self.reusable(), "yes\n")

    def test_any_difference_that_the_replay_can_see(self):
        self.assertEqual(self.reusable(built=self.ENGINE.replace("1", "7", 1)), "no\n")
        self.assertEqual(self.reusable(built=self.ENGINE.split("\n", 1)[1]), "no\n")
        for path in ("adapters/state/a.py", "adapters/block.py", "parity/data/release.json", "tools/evm/prepare.sh", "tools/release/verify.sh",
                     "workspace.blood", "evidence/osaka-corpus/summary.json", "evidence/amsterdam-corpus/summary.json",
                     "evidence/transactions/results.jsonl", "evidence/S02/a.json", "evidence/state-baseline/manifest.jsonl", "evidence/sprint/replay.sh",
                     ".github/workflows/boat.yml", ".cargo/config.toml", "rust-toolchain", "rust-toolchain.toml"):
            with self.subTest(path):
                self.write(path, "changed\n")
                self.commit()
                self.assertEqual(self.reusable(), "no\n")
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_a_commit_that_says_nothing(self):
        self.assertEqual(self.reusable("absent"), "no\n")
        self.git("rm", "-q", "evidence/release-readiness/engine.sha256")
        self.commit()
        self.assertEqual(self.reusable("HEAD"), "no\n")


class Release(Gates):
    """The real verify.sh and replay.sh in an invented checkout. Its `blood` writes its last argument as the program."""

    def setUp(self):
        super().setUp()
        (self.root / ".git/info/exclude").write_text("/bin/\n/prepared/\n/out*/\n")
        for name in ("evidence/sprint/replay.sh", "tools/release/verify.sh", "tools/release/clean-env.sh"):
            self.write(name, (ROOT / name).read_text())
        self.write("tools/evm/prepare.sh", ":\n")
        self.write("tools/release/pin-linker.sh", 'mkdir "$1"; cp bin/bevm-cc "$1"\n')
        for name in ("evidence/S02", "evidence/osaka-corpus", "evidence/amsterdam-corpus", "evidence/state-baseline", "evidence/transactions"):
            self.write(f"{name}/a", "x\n")
        self.write("workspace.blood", "x\n")
        self.write("parity/SHA256SUMS", "")
        # The kit part comes before the replay, and then only the replay counts here.
        self.write("bin/sha256sum", '#!/bin/sh\n[ "$*" = "--check --quiet SHA256SUMS" ] || exec %s "$@"\n' % shutil.which("sha256sum"))
        self.write("bin/python3", '#!/bin/sh\ncase "$*" in *parity*) exit 0;; *corpus_score*) exit 9;; esac\nexec %s "$@"\n' % sys.executable)
        self.write("bin/nproc", "#!/bin/sh\necho 4\n")
        self.write("bin/rustc", "#!/bin/sh\necho rustc\n")
        self.write("bin/cargo", '#!/bin/sh\nfor last; do :; done\nmkdir -p "$last/release"; echo native > "$last/release/native-precompile"\n')
        self.write("bin/blood", '#!/bin/sh\n[ "$1" = build ] || { echo "blood"; exit; }\necho "${BLOOD_CC##*/} ${5##*/} $(cat core/a.blood)" > "$5"\n')
        self.write("bin/bevm-cc", "#!/bin/sh\necho cc\n")
        self.write("prepared/env", f'export BLOOD_LIBLLVM=/dev/null REVM_FRAME=/dev/null BLOOD_CC="{self.root}/bin/bevm-cc"\n')
        for path in (self.root / "bin").iterdir():
            path.chmod(0o755)
        self.commit()

    def verify(self, *args):
        """Everything it wrote to NEW_DIR/replay/steps.log without the times, and the process."""
        out = Path(tempfile.mkdtemp()) / "out"
        self.addCleanup(shutil.rmtree, out.parent)
        done = run("bash", self.root / "tools/release/verify.sh", out, "--prepared", self.root / "prepared", *args, cwd=self.root,
                   PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")
        steps = out / "replay/steps.log"
        return out, [line.split("] ", 1)[1] for line in steps.read_text().splitlines()] if steps.exists() else done.stderr, done

    def record(self):
        """Commit the digests of the engine as it is now, and return the commit."""
        out, steps, done = self.verify("--build-only")
        self.assertEqual((done.returncode, steps), (0, ["build", "built only"]), done.stderr)
        self.assertIn("BUILT, NOT TESTED", done.stdout)
        self.assertFalse((out / "summary.json").exists())
        self.assertEqual((out / "replay/bin/bevm-tx").read_text(), f"bevm-cc bevm-tx {(self.root / 'core/a.blood').read_text()}")
        self.assertTrue((out / "linker").is_dir(), "it has to build with the linker of CI")
        self.write("evidence/release-readiness/engine.sha256", (out / "engine.sha256").read_text())
        self.commit()
        return self.git("rev-parse", "HEAD")

    def test_an_equal_engine_leaves_out_the_corpora(self):
        proven = self.record()
        self.write("tests/a.py", "new\n")
        self.commit()
        _, steps, done = self.verify("--reuse", proven)
        self.assertEqual(steps[:3], ["build", f"full corpus of Osaka and of Amsterdam: the results of {proven}, which has the same engine", "transactions, 94"])
        self.assertNotIn("VERIFIED", done.stdout.replace("NOT VERIFIED", ""))

    def test_everything_else_runs_them(self):
        proven = self.record()
        self.assertEqual(self.verify()[1][:2], ["build", "full corpus of Osaka and of Amsterdam"])
        self.assertEqual(self.verify("--reuse", "f" * 40)[1][1:3],
                         [f"not reused: {'f' * 40} is not in this clone", "full corpus of Osaka and of Amsterdam"])
        self.write("core/a.blood", "another engine\n")
        self.commit()
        self.assertEqual(self.verify("--reuse", proven)[1][1:3],
                         [f"not reused: the engine or its replay differs from {proven}", "full corpus of Osaka and of Amsterdam"])

    def test_the_expected_count_has_the_tests_of_every_package(self):
        """A package that Blood tests and the count leaves out would stop every run."""
        self.write("workspace.blood", 'Workspace {\n    members: ["core/*", "extra/*"]\n}\n')
        for name in ("core/a/package.blood", "extra/new/package.blood"):
            self.write(name, "Package {}\n")
        for name in ("core/a/a_tests.blood", "extra/new/n_tests.blood", "extra/new/m_tests.blood", "extra/loose/no_package.blood"):
            self.write(name, 'test "x" {}\n')
        self.write("bin/blood", "#!/bin/sh\necho ok listed=0 picked=3 executed=3 passed=3 failed=0 skipped=0 refused=0\n")
        self.commit()
        function = re.search(r"^blood_tests\(\) \{.*?^\}\n", (ROOT / "tools/release/verify.sh").read_text(), re.M | re.S)[0]
        done = run("bash", "-c", f"set -euo pipefail; out=.; mkdir logs; {function}blood_tests vm", cwd=self.root, PATH=f"{self.root / 'bin'}:{os.environ['PATH']}")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class Summary(unittest.TestCase):
    """What summary.py writes after a run that passed."""

    def summary(self, last, amsterdam):
        with tempfile.TemporaryDirectory() as temp:
            out, commit = Path(temp), run("git", "rev-parse", "HEAD").stdout.strip()
            (out / "logs").mkdir()
            (out / "replay/amsterdam").mkdir(parents=True)
            for name in ("vm", "native", "release"):
                (out / f"logs/tests-{name}").write_text("ok listed=0 passed=7 failed=0\n")
            (out / "logs/cargo.log").write_text("test result: ok. 2 passed\n")
            (out / "tests.json").write_text("{}")
            (out / "replay/toolchain.txt").write_text(f"{commit}\nblood\n")
            (out / "replay/steps.log").write_text(f"[0 s] build\n[9 s] {last}\n")
            for name in ("binaries", "results"):
                (out / f"replay/{name}.sha256").write_text(f"{'1' * 64}  x\n")
            if amsterdam:
                (out / "replay/amsterdam/results.sha256").write_text(f"{'2' * 64}  full.jsonl\n")
            done = run("python3", "-I", "-B", ROOT / "tools/release/summary.py", out, commit, "", "9", BLOOD_LIBLLVM="/dev/null")
            return json.loads(done.stdout) if done.returncode == 0 else done.stderr

    def test_it_names_the_commit_whose_corpora_stand_in(self):
        whole = self.summary("all checks hold: 14664 corpus", True)
        self.assertEqual((whole["corporaReusedFrom"], whole["amsterdam"]), (None, {"full.jsonl": "2" * 64}))
        reused = self.summary("all other checks hold: 94 transactions. Both corpora are reused from abc", False)
        self.assertEqual((reused["corporaReusedFrom"], reused["amsterdam"]), ("abc", {}))

    def test_a_run_that_does_not_say_is_refused(self):
        for last, amsterdam in (("all checks hold: 14664 corpus", False), ("all other checks hold. Both corpora are reused from abc", True)):
            with self.subTest(last):
                self.assertIn("neither ran both corpora", self.summary(last, amsterdam))


class Workflow(unittest.TestCase):
    def test_only_a_pull_request_reuses_a_result(self):
        text = (ROOT / ".github/workflows/boat.yml").read_text()
        scope = text.split("  scope:\n")[1].split("\n  verify:")[0]
        self.assertEqual(text.count("plan.sh"), 1)
        self.assertIn("if [[ $GITHUB_EVENT_NAME == pull_request ]]; then\n            bash tools/ci/plan.sh HEAD^1 HEAD\n", scope)
        # Without the history, the replay could never compare itself with the commit.
        self.assertIn("fetch-depth: 0", text.split("\n  native:\n")[1].split("actions/cache")[0])
        self.assertIn("reuse: ${{ steps.scope.outputs.reuse }}", scope)
        self.assertIn("quick: ${{ steps.scope.outputs.quick || '[\"tools/ci/verify.sh\", \"tools/blood/check.sh\", \"tools/ci/embed.sh\"]' }}", scope)

    def test_the_commit_check_never_skips(self):
        # GitHub counts a skipped check as passed, so skipping it after an edit would hide an earlier failure.
        self.assertNotRegex((ROOT / ".github/workflows/commits.yml").read_text(), r"(?m)^    if:")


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
