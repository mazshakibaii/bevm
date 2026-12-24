"""The bundled agent skills must be exactly the pinned upstream files, with their licences beside them."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / ".agents"
SKILLS = ["blood", "code-review", "codebase-design", "diagnosing-bugs", "domain-modeling", "pr", "prototype", "research",
          "tdd", "wizard"]
LICENCES = {".agents/licenses/blood.txt", ".agents/licenses/mattpocock-skills.txt"}


class Skills(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = json.loads((AGENTS / "skills.lock.json").read_text())

    def test_only_the_kept_skills_are_present(self):
        self.assertEqual(sorted(p.name for p in (AGENTS / "skills").iterdir()), SKILLS)
        for name in SKILLS:
            self.assertTrue((AGENTS / "skills" / name / "SKILL.md").is_file(), name)

    def test_every_bundled_file_is_pinned(self):
        found = {str(p.relative_to(ROOT)) for p in (AGENTS / "skills").rglob("*") if not p.is_dir()}
        self.assertEqual(set(self.lock["files"]), found | LICENCES)

    def test_files_match_their_upstream_blobs(self):
        for name, oid in self.lock["files"].items():
            data = (ROOT / name).read_bytes()
            self.assertEqual(hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest(), oid, name)

    def test_blood_guide_matches_the_baseline_compiler(self):
        baseline = json.loads((ROOT / "parity/data/baselines.json").read_text())["blood"]["commit"]
        self.assertEqual(self.lock["blood"]["commit"], baseline)


if __name__ == "__main__":
    unittest.main()
