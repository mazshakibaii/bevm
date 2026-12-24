"""S07 seams: eligible(), transition_valid(), explore(), run(), reconstruct(), cost() and the committed evidence.
Expected values are hand-worked from evidence/S01 and the handover, not recomputed from the model."""
from dataclasses import replace
import hashlib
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

    def test_commitment_matches_a_hand_written_post_state(self):
        # Written out by hand, so a change to root(), execute() or the frozen model is noticed.
        text = ("State(height=1, seller_units=0, buyer_units=100, buyer_pence=0, seller_pence=100000, "
                "receipts=(('A', Intent(key='A', units=100, unit_pence=1000, domain='pilot', policy=1, expires=20)),))")
        a = r.PROPOSALS["A"]
        self.assertEqual(a.post_root, hashlib.sha256(text.encode()).hexdigest())
        for wrong in (a._replace(parent_root=a.post_root), a._replace(index=2), a._replace(post_root=a.parent_root)):
            self.assertFalse(r.transition_valid(r.PARENT, wrong))

    def test_stale_writer_cannot_append(self):
        w = r.fenced()
        s = r.run(w, ("failover",), ("append", 1, "A"))
        self.assertEqual((s[0], s[1]), (2, ()))                      # epoch 2, empty log
        self.assertEqual(r.run(replace(w, init=s), ("append", 2, "B"), ("append", 1, "A"))[1], ("B",))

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
        for route in (r.anchored(), r.anchored(proofs=True), r.bft(), r.canton(), r.canton(byzantine={"Sam", "TEST registrar", "Bea"}),
                      r.canton(byzantine={"Sam"}, contested=("TEST",)), r.cash()):
            self.assertIsNone(r.explore(route).violation)

    def test_removing_the_rule_or_trust_assumption_is_detected(self):
        both = {"contract without parent check": r.anchored(guard=False, proofs=True),
                "1/3 of stake equivocates": r.anchored(byzantine=2),
                "1/3 of validators equivocate": r.bft(byzantine=2),
                "every confirmer on both legs lies":
                    r.canton(byzantine={"Sam", "TEST registrar", "Bea", "Cash issuer"}),
                "only units contested, both TEST confirmers lie":
                    r.canton(byzantine={"Sam", "TEST registrar"}, contested=("TEST",))}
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
        s = r.run(replace(route, init=s), *[("vote", v, 1) for v in (0, 1, 2)], ("observe",))
        self.assertEqual(route.final(s), {"B"})

    def test_batch_contract_refuses_bad_proof_and_missing_data(self):
        zk, votes = r.anchored(proofs=True), [("vote", v, 0) for v in (0, 1, 2)]
        for proof_ok, data_ok in ((False, True), (True, False), (False, False)):
            s = r.run(zk, ("include", "A", 0, proof_ok, data_ok), *votes, ("observe",))
            self.assertEqual((s[0], zk.final(s)), (((), ()), set()))
        s = r.run(zk, ("include", "A", 0, True, True), *votes, ("observe",))
        self.assertEqual((s[0], zk.final(s)), ((("A",), ()), {"A"}))

    def test_batch_acceptance_reorgs_with_the_base_chain(self):
        zk = r.anchored(proofs=True)
        s = r.run(zk, ("include", "A", 0, True, True), ("observe",))
        self.assertEqual((zk.canon(s), zk.final(s)), ({"A"}, set()))
        s = r.run(replace(zk, init=s), ("head", 1), ("include", "B", 1, True, True))
        self.assertEqual((zk.canon(s), zk.final(s)), ({"B"}, set()))
        s = r.run(replace(zk, init=s), *[("vote", v, 1) for v in (0, 1, 2)], ("head", 0), ("observe",))
        self.assertEqual((s[1], zk.canon(s), zk.final(s)), (1, {"B"}, {"B"}))   # head cannot leave finality

    def test_canton_timeout_rejects_and_lost_sequencer_stalls(self):
        c = r.canton()
        s = r.run(c, ("sequence", "A"), ("respond", "Sam", "A"), ("deadline", "A"), ("respond", "TEST registrar", "A"))
        self.assertEqual((c.final(s), r.verdicts(s)), (set(), {"A": "rejected"}))
        self.assertEqual(r.run(c, ("sequencer down",), ("sequence", "A")), r.run(c, ("sequencer down",)))

    def test_external_cash_release_needs_both_issuers(self):
        # S01 trade step 4: pending at lock expiry requires both issuers to reconcile before release
        route, lock = r.cash(), lambda *t: r.run(r.cash(), "lock expires", "bank fails", *t, "release")[-1]
        cash_issuer, registrar = "cash issuer reconciles", "TEST registrar reconciles"
        self.assertEqual([lock(), lock(cash_issuer), lock(registrar), lock(cash_issuer, registrar)],
                         ["held", "held", "held", "released"])
        early = r.run(route, "lock expires", cash_issuer, registrar, "bank settles", "release")
        self.assertEqual(early[-1], "held")     # the bank was still pending when its issuer looked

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

    def test_canton_bytes_per_submission_and_per_final(self):
        # fixed = (10 days * 800 + 3,000) / 9,945,000 = 0.0011061. (0.05 - 0.0011061) * 1.30 = $0.063562
        # / $60 per MB = 1,059 bytes per final. 95 submissions per 85 finals, so 1,059.4 * 85/95 = 948 each
        t = costs.thresholds()
        self.assertEqual((t["canton_bytes_per_final"], t["canton_bytes_per_submission"]), (1059, 948))

    def test_ethereum_gas_for_the_mix_and_for_successes_only(self):
        # (85 * 150,000 + 10 * 50,000) * 12 s = 159M. 100 * 150,000 * 12 s = 180M
        t = costs.thresholds()
        self.assertEqual(t["ethereum_gas_per_slot_100_inputs_per_s_s01_mix"], 159_000_000)
        self.assertEqual(t["ethereum_gas_per_slot_100_successes_per_s"], 180_000_000)

    def test_zero_finals_fails(self):
        with self.assertRaises(ValueError):
            costs.cost("Fenced writer", "base", finals=0)


class Evidence(unittest.TestCase):
    def test_results_replay_exactly(self):
        saved = json.loads((ROOT / "evidence/S07/results.json").read_text())
        self.assertEqual(saved, json.loads(json.dumps(run.results())))

    def test_walk_outcomes_by_hand(self):
        """Literals reasoned from the rules, so regenerating results.json cannot hide a change."""
        reorg = {"batch A accepted then reorged out before finality": [],
                 "batch B finalised on the winning branch": ["B"]}
        self.assertEqual(run.walks(), {
            "Fenced writer": {
                "W1 commits A, crashes, W2 restores then tries B": ["A"],
                "stale W1 tries A after W2 took the epoch": [],
                "disk withheld, off-host log intact": True, "disk and off-host log lost": False},
            "Existing Ethereum": {
                "A included then reorged out before finality": [], "B finalised on the winning branch": ["B"],
                "only 2 of 4 stakes vote": [], "one node withholds, another serves": True},
            "Validity rollup": {
                "sequencer lost before posting": [], "bad proof posted": [], "valid proof posted without data": [],
                "A accepted then valid B offered": ["A"], **reorg,
                "blob pruned, own archive kept": True, "blob pruned, no archive": False},
            "Validium": {
                "sequencer lost before posting": [], "bad proof posted": [], "committee refuses to attest": [], **reorg,
                "final, then every member withholds": [["A"], False], "final, then one member serves": True},
            "Consortium BFT": {
                "2 of 4 validators available": [], "third validator returns": ["A"],
                "validator restores from an honest peer": True},
            "Canton/Daml": {
                "sequencer lost": {}, "TEST registrar withholds confirmation to the deadline": {"A": "rejected"},
                "cash issuer withholds confirmation to the deadline": {"A": "rejected"},
                "A then B sequenced, all four confirmers honest": {"A": "committed", "B": "rejected"},
                "observer of both legs keeps history": True,
                "participant beyond sequencer retention, no backup": False},
            "External cash on any route": {
                "lock expires while bank pending, then release": ("pending", "pending", False, True, "held"),
                "bank failed, only cash issuer reconciled, then release": ("fails", "fails", False, True, "held"),
                "bank failed, only TEST registrar reconciled, then release": ("fails", "pending", True, True, "held"),
                "bank failed, both issuers reconciled, then release": ("fails", "fails", True, True, "released"),
                "bank settled, both issuers reconciled, release refused then delivery made":
                    ("settles", "settles", True, True, "delivered")}})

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
        self.assertLessEqual({("Received", "Pending"), ("Ordered", "Pending")}, edges)     # lost sequencer
        self.assertFalse({b for a, b in edges if a == "Pending"} & {"Rejected", "Expired", "Finalised"})


if __name__ == "__main__":
    unittest.main()
