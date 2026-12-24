"""S07 seams: valid(), explore(), run(), reconstruct(), cost() and the committed evidence.
Expected values are hand-worked from evidence/S01 and the handover, not recomputed from the model."""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/finality"))
import costs
import routes as r
import run


class Successors(unittest.TestCase):
    def test_two_valid_successors_of_one_parent(self):
        a, b = r.PROPOSALS["A"], r.PROPOSALS["B"]
        self.assertEqual((a.parent_root, a.index), (b.parent_root, b.index))
        self.assertNotEqual(a.post_root, b.post_root)
        for p in (a, b):
            self.assertTrue(r.eligible(p.intent) and r.transition_valid(r.PARENT, p))
            post = r.execute(r.PARENT, p.intent)
            self.assertEqual((post.buyer_units, post.buyer_pence, post.seller_units, post.seller_pence),
                             (100, 0, 0, 100000))

    def test_fenced_writer_ablation(self):
        self.assertIsNone(r.explore(r.fenced()).violation)
        self.assertIsNone(r.explore(r.fenced(fence=False)).violation)
        self.assertIsNotNone(r.explore(r.fenced(parent_check=False)).violation)

    def test_proofs_answer_different_questions(self):
        a = r.PROPOSALS["A"]
        self.assertEqual((r.eligible(a.intent, revoked=True), r.transition_valid(r.PARENT, a)), (False, True))
        over = r.Intent("C", units=101)
        self.assertTrue(r.eligible(over))
        self.assertFalse(r.transition_valid(r.PARENT, r.Proposal(over, r.root(r.PARENT), 1, a.post_root)))
        self.assertFalse(r.transition_valid(r.PARENT, a._replace(post_root=r.PROPOSALS["B"].post_root)))


class Routes(unittest.TestCase):
    def test_safe_configurations_close_without_violation(self):
        for route in (r.anchored(), r.anchored(proofs=True), r.bft(), r.canton(), r.canton(byzantine={"Sam"}), r.cash()):
            self.assertIsNone(r.explore(route).violation)

    def test_removing_the_rule_or_trust_assumption_is_detected(self):
        both = {"contract without parent check": r.anchored(guard=False, proofs=True),
                "1/3 of stake equivocates": r.anchored(byzantine=2),
                "1/3 of validators equivocate": r.bft(byzantine=2),
                "every confirmer of the holding lies": r.canton(byzantine={"Sam", "TEST registrar"})}
        for name, route in both.items():
            with self.subTest(name):
                self.assertEqual(r.explore(route).violation[0], "both final")
        self.assertEqual(r.explore(r.anchored(release="head")).violation[0], "final reversed")
        self.assertEqual(r.explore(r.cash(timeout_releases=True)).violation[0], "both final")

    def test_three_of_four_votes_are_needed(self):
        two = r.run(r.bft(), ("vote", 0, "A"), ("vote", 1, "A"))
        self.assertEqual(r.bft().final(two), set())
        self.assertEqual(r.bft().final(r.run(r.bft(), ("vote", 0, "A"), ("vote", 1, "A"), ("vote", 2, "A"))), {"A"})

    def test_reorg_moves_inclusion_and_only_finality_reports(self):
        route = r.anchored()
        s = r.run(route, ("include", "A", 0, True, True), ("observe",), ("head", 1), ("include", "B", 1, True, True))
        self.assertEqual(route.final(s), set())
        s = r.run(r.Route(s, *list(vars(route).values())[1:]), *[("vote", v, 1) for v in (0, 1, 2)], ("observe",))
        self.assertEqual(route.final(s), {"B"})

    def test_canton_timeout_rejects_and_lost_sequencer_stalls(self):
        c = r.canton()
        s = r.run(c, ("sequence", "A"), ("respond", "Sam", "A"), ("deadline", "A"), ("respond", "TEST registrar", "A"))
        self.assertEqual((c.final(s), r.verdicts(s)), (set(), {"A": "rejected"}))
        self.assertEqual(r.run(c, ("sequencer down",), ("sequence", "A")), r.run(c, ("sequencer down",)))

    def test_reconstruction_needs_an_authentic_copy(self):
        post = r.PROPOSALS["A"].post_root
        good, forged = (r.PROPOSALS["A"].intent,), (r.PROPOSALS["B"].intent,)
        self.assertEqual(r.reconstruct(post, [None, forged, good]).buyer_units, 100)
        self.assertIsNone(r.reconstruct(post, [None, forged]))


class Costs(unittest.TestCase):
    def test_s01_denominator(self):
        # (100/s * 3600 s + 500/s * 60 s) * 30 days = 11,700,000 inputs, 85% new valid
        self.assertEqual(costs.FINALS, 9_945_000)

    def test_hand_worked_variable_cost_includes_failures(self):
        # 10 failures reach the route per 85 finals. $1.00 * 95/85 / 1.30 and
        # (150,000 + 50,000 * 10/85) gas * 1 gwei * $3,000 / 1.30
        self.assertAlmostEqual(costs.cost("Canton/Daml", "base")["variable"], 0.859729, 5)
        self.assertAlmostEqual(costs.cost("Existing Ethereum", "base")["variable"], 0.359729, 5)

    def test_zero_finals_fails(self):
        with self.assertRaises(ValueError):
            costs.cost("Fenced writer", "base", finals=0)


class Evidence(unittest.TestCase):
    def test_results_replay_exactly(self):
        saved = json.loads((ROOT / "evidence/S07/results.json").read_text())
        self.assertEqual(saved, json.loads(json.dumps(run.results())))

    def test_every_s01_constraint_and_route_is_mapped(self):
        matrix = (ROOT / "evidence/S07/trust-matrix.md").read_text()
        rows = [x.split("|") for x in (ROOT / "evidence/S01/targets.md").read_text().splitlines()
                if x.startswith("| ") and "?" in x.split("|")[1]]
        self.assertEqual(len(rows), 14)
        for row in rows:
            line = next(x for x in matrix.splitlines() if x.startswith("|" + row[1]))
            self.assertEqual(len([c for c in line.split("|")[2:-1] if c.strip()]), 6, row[1])

    def test_receipt_diagram_never_skips_finality(self):
        text = (ROOT / "evidence/S07/receipt-states.md").read_text()
        edges = set(re.findall(r"^  (\w+) --> (\w+)", text, re.M))
        self.assertEqual({a for a, b in edges if b == "Finalised"}, {"Committed", "Disputed"})
        self.assertEqual({a for a, b in edges if b == "Reconciled"}, {"Finalised"})
        self.assertFalse({b for a, b in edges if a == "Pending"} & {"Rejected", "Expired", "Finalised"})


if __name__ == "__main__":
    unittest.main()
