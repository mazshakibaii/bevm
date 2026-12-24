import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from slices import QUEUE, eligible


def fake(closed=()):
    return [dict(number=i["number"], state="closed" if i["number"] in closed else "open",
                 labels=[{"name": "ready-for-agent"}], assignees=[]) for i in QUEUE]


class Discovery(unittest.TestCase):
    def test_frontier(self):
        numbers = lambda rows: [i["number"] for i in eligible(rows)]
        self.assertEqual(numbers(fake()), [1])
        self.assertEqual(numbers(fake([1])), [2, 6, 7])
        self.assertEqual(numbers(fake([1, 2])), [3, 4, 6, 7])
        self.assertEqual(numbers(fake([1, 2, 3])), [4, 5, 6, 7])
        self.assertEqual(numbers(fake(range(1, 8))), [8])
        self.assertEqual(numbers(fake(range(1, 9))), [])

    def test_blockers_and_assignments(self):
        for update in ({"assignees": ["operator"]}, {"labels": []},
                       {"issue_dependencies_summary": {"blocked_by": 1}},
                       {"labels": [{"name":"ready-for-agent"}, {"name":"needs-info"}]}):
            rows = fake()
            rows[0].update(update)
            self.assertEqual(list(eligible(rows)), [])
        self.assertEqual(list(eligible(fake()[1:])), [])

    def test_briefs_and_caps(self):
        spikes = json.loads((ROOT / "parity/data/roadmap.json").read_text())["spikes"]
        self.assertEqual(len(QUEUE), len(spikes))
        self.assertEqual(sum(i["days"] for i in QUEUE), 10)
        for item, spike in zip(QUEUE, spikes):
            self.assertEqual((item["spike"],item["days"]), (spike["id"],spike["days"]))
            self.assertTrue(all(n < item["number"] for n in item["blocked_by"]))
            body = subprocess.check_output([sys.executable, "-B", str(ROOT / "tools/slices.py"),
                                            "brief", str(item["number"])], text=True)
            self.assertIn(spike["work"], body)
            self.assertIn("evidence/"+spike["id"]+"/report.md", body)
            self.assertIn("Blocked by: "+(", ".join("#"+str(n) for n in item["blocked_by"]) or "None"), body)

    def test_vendored_skills(self):
        lock = json.loads((ROOT/"third_party/skills.lock.json").read_text())
        self.assertEqual(lock["blood"]["commit"],
                         json.loads((ROOT/"parity/data/baselines.json").read_text())["blood"]["commit"])
        for name, oid in lock["files"].items():
            data = (ROOT/name).read_bytes()
            self.assertEqual(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest(),oid,name)
        self.assertEqual(len(list((ROOT/".agents/skills").glob("*/SKILL.md"))),21)
