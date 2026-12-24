"""S06 contract-only DvP, checked at the transaction boundary: status, return data, logs, balances, gas and nonce.

Balances come from evidence/S01/trade.md. Addresses, terms, heads and the event topic were calculated with
eth-abi, rlp and eth-hash, not with the harness, solc or the EVM. The committed traces are checked by default.
Set DVP_RUNNER to a binary from experiments/dvp/build.sh to replay them.
"""
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "experiments/dvp"), str(ROOT / "parity/tools")]
import harness
import settlement_model as toy

P0 = {"Bea.units": 0, "Bea.pence": 100000, "Sam.units": 100, "Sam.pence": 0}
DONE = {"Bea.units": 100, "Bea.pence": 0, "Sam.units": 0, "Sam.pence": 100000}
TERMS = "0x9a0f77e3272b99b0cccd769cb2e8a347e24e724cf9edcc130f3dc3686596e02e"
HEAD_I1 = "0xd57baaf2f324fb050eb43727a95d0bb40fd738f37a471f2fc40eac8f8951c380"
HEAD_I2 = "0x01369f12f6dfd5fa44e89287f515374d2ba51c75e9550bc3af0a929bd382590a"
NONE = ["None", 0, None, "0x" + "00" * 32]
SETTLED = ["Settled", 1, None, TERMS]


class Dvp(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.runs = harness.load()

    def calls(self, name):
        return [t for t in self.runs[name]["txs"] if t["label"] in ("settle", "attempt")]

    def states(self, name):
        return self.runs[name]["states"]

    def assertBalances(self, state, expected):
        self.assertEqual({k: state[k] for k in expected}, expected)

    def assertUnchanged(self, name, tx=0, before=-2, after=-1):
        """No asset, allowance, order or record effect and no log, yet the sender still paid."""
        self.assertEqual(self.states(name)[before], self.states(name)[after])
        t = self.calls(name)[tx]
        self.assertIn(t["status"], ("revert", "halt"))
        self.assertEqual(t["events"], [])
        self.assertGreaterEqual(t["gas_used"], 21000)
        self.assertEqual(t["nonce"][1], t["nonce"][0] + 1)

    # The trade

    def test_success_settles_the_s01_trade_in_one_call(self):
        before, after = self.states("success")
        self.assertBalances(before, P0 | {"allowance.units": 100, "allowance.pence": 100000, "head": "P0", "sequence": 0})
        self.assertBalances(after, DONE | {"allowance.units": 0, "allowance.pence": 0, "head": HEAD_I1, "sequence": 1})
        self.assertEqual(after["record.I1"], SETTLED)
        call, = self.calls("success")
        self.assertEqual([(c["depth"], c["to"], c["result"]) for c in call["calls"]],
                         [(0, "DvP", "Return"), (1, "TEST", "Return"), (1, "GBP-test", "Return")])

    def test_success_receipt_matches_raw_literals(self):
        call, = self.calls("success")
        n = lambda v: f"{v:064x}"
        bea, sam = ("0x" + "00" * 12 + b * 20 for b in ("44", "55"))
        transfer = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
        name = lambda s: "0x" + s.encode().hex().ljust(64, "0")
        self.assertEqual(call["status"], "success")
        self.assertEqual(call["output"], "0x" + n(1) + n(1))
        self.assertEqual(call["logs"], [
            {"address": "0x8f7a45ebde059392e46a46dcc14ab24681a961ea", "topics": [transfer, sam, bea], "data": "0x" + n(100)},
            {"address": "0x659b375d76a8e9a2c68da8818022d6561aa60845", "topics": [transfer, bea, sam], "data": "0x" + n(100000)},
            {"address": "0x504c121153ff3534566430504c2b05ad27c7cd6f",
             "topics": ["0x9ab5ad0cddf286eeaa185f60ca1f7c06d8c6eda95595f5c88a554ecee5524a8b", name("I1"), name("F1"), TERMS],
             "data": "0x" + n(1) + n(100) + n(100000) + HEAD_I1[2:]}])
        self.assertEqual(call["events"][2], dict(emitter="DvP", event="Settled", id="I1", fill="F1", terms=TERMS,
                                                 sequence=1, units=100, pence=100000, head=HEAD_I1))

    def test_every_transaction_reconciles_gas_and_nonce(self):
        checked = 0
        for name, run in self.runs.items():
            for t in run["txs"]:
                with self.subTest(name, tx=t["label"]):
                    paid, tip = t["wei"][0] - t["wei"][1], t["beneficiary_wei"][1] - t["beneficiary_wei"][0]
                    gas = t.get("gas_used", 0)
                    self.assertEqual((paid, tip), (gas * 10, gas * 3))  # price 10, base fee 7 burned
                    self.assertEqual(t["nonce"][1] - t["nonce"][0], 0 if t["status"] == "not-executed" else 1)
                    checked += 1
        self.assertGreater(checked, 100)

    def test_both_assets_are_conserved_in_every_state(self):
        for name, run in self.runs.items():
            for s in run["states"]:
                with self.subTest(name):
                    self.assertEqual(sum(s[w + ".units"] for w in ("Bea", "Sam", "Kim")), s["supply.units"])
                    self.assertEqual(sum(s[w + ".pence"] for w in ("Bea", "Sam", "Kim")), s["supply.pence"])
                    self.assertEqual((s["supply.units"], s["supply.pence"]),
                                     (200, 200000) if "fill-reused" in name else (100, 100000))

    # Second leg

    def test_failed_second_leg_undoes_the_delivery_that_ran(self):
        for name, reason in (("cash-frozen", ["Frozen", "Bea"]), ("cash-short", ["InsufficientBalance", "Bea", 100000, 100100])):
            with self.subTest(name):
                self.assertUnchanged(name)
                self.assertBalances(self.states(name)[-1], P0)
                call, = self.calls(name)
                self.assertEqual(call["error"], reason)
                top, delivery, payment = call["calls"]
                self.assertEqual((delivery["to"], delivery["result"], payment["to"], payment["result"], top["result"]),
                                 ("TEST", "Return", "GBP-test", "Revert", "Revert"))
                self.assertEqual(delivery["events"], [dict(emitter="TEST", event="Transfer", sender="Sam", to="Bea", value=100)])

    def test_plain_revert_leaves_the_id_usable(self):
        first, second = self.calls("revert-then-retry")
        self.assertEqual((first["status"], first["error"]), ("revert", ["Frozen", "Bea"]))
        self.assertEqual((second["status"], second["returned"]), ("success", ["Settled", 1]))
        self.assertBalances(self.states("revert-then-retry")[-1], DONE)

    def test_attempt_records_a_terminal_rejection(self):
        reject, *retries = self.calls("attempt-frozen")
        before, rejected, after = self.states("attempt-frozen")
        self.assertEqual((reject["status"], reject["returned"]), ("success", ["Rejected", 0]))
        self.assertEqual(reject["events"], [dict(emitter="DvP", event="Rejected", id="I1", terms=TERMS, reason=["Frozen", "Bea"])])
        self.assertEqual({k for k in before if before[k] != rejected[k]}, {"record.I1"})
        self.assertEqual(rejected["record.I1"], ["Rejected", 0, ["Frozen", "Bea"], TERMS])
        for retry in retries:  # the freeze has been lifted
            self.assertEqual(retry["returned"], ["Rejected", 0])
            self.assertEqual(retry["events"], [dict(emitter="DvP", event="Replayed", id="I1", disposition="Rejected", sequence=0)])
        self.assertEqual(after, rejected)

    def test_attempt_records_each_other_allowlisted_reason(self):
        for name, record, reason in (("attempt-revoked", "I1", ["NotGranted", "Sam"]),
                                     ("attempt-short", "I1", ["InsufficientBalance", "Bea", 100000, 100100]),
                                     ("attempt-allowance", "I1", ["InsufficientAllowance", "Bea", 99999, 100000]),
                                     ("attempt-fill-reused", "I3", ["FillAlreadySettled", "F1", "I1"])):
            with self.subTest(name):
                call = self.calls(name)[-1]
                self.assertEqual((call["status"], call["returned"]), ("success", ["Rejected", 0]))
                self.assertEqual([(e["event"], e["reason"]) for e in call["events"]], [("Rejected", reason)])
                state = self.states(name)[-1]
                self.assertEqual(state["record." + record][:3], ["Rejected", 0, reason])
                self.assertBalances(state, {"Bea.units": 100, "Bea.pence": 100000, "Sam.units": 100, "Sam.pence": 100000}
                                    if record == "I3" else P0)

    # Authority

    def test_expiry_is_exclusive_at_tick_20(self):
        self.assertEqual(self.calls("tick-19")[0]["returned"], ["Settled", 1])
        self.assertBalances(self.states("tick-19")[-1], DONE)
        self.assertUnchanged("tick-20")
        self.assertEqual(self.calls("tick-20")[0]["error"], ["Expired", 20, 20])
        self.assertBalances(self.states("attempt-expired")[-1], P0)
        self.assertEqual(self.states("attempt-expired")[-1]["record.I1"], ["Rejected", 0, ["Expired", 20, 20], TERMS])

    def test_revoked_grant_and_foreign_writer_are_refused(self):
        revoked, = self.calls("revoked")
        self.assertEqual((revoked["status"], revoked["error"]), ("revert", ["NotGranted", "Sam"]))
        self.assertBalances(self.states("revoked")[-1], P0 | {"record.I1": NONE})
        self.assertEqual([c["error"] for c in self.calls("not-writer")], [["NotWriter"]] * 2)
        self.assertBalances(self.states("not-writer")[-1], P0 | {"record.I1": NONE})

    # Idempotence

    def test_identical_retry_returns_the_saved_disposition_even_after_expiry(self):
        first, *retries = self.calls("duplicate")
        settled, after = self.states("duplicate")
        self.assertEqual(first["returned"], ["Settled", 1])
        for retry in retries:
            self.assertEqual((retry["status"], retry["returned"]), ("success", ["Settled", 1]))
            self.assertEqual(retry["events"], [dict(emitter="DvP", event="Replayed", id="I1", disposition="Settled", sequence=1)])
            self.assertEqual({c["to"] for c in retry["calls"]}, {"DvP"})  # no asset is called
        self.assertBalances(after, DONE)
        self.assertEqual(settled, after)

    def test_changed_terms_conflict_and_keep_the_record(self):
        for tx in (1, 2):
            self.assertUnchanged("changed-terms", tx)
            self.assertEqual(self.calls("changed-terms")[tx]["error"], ["IdConflict", "I1"])
        self.assertBalances(self.states("changed-terms")[-1], DONE | {"record.I1": SETTLED})

    def test_one_fill_settles_once_under_any_id(self):
        self.assertUnchanged("fill-reused", 1)
        self.assertEqual(self.calls("fill-reused")[1]["error"], ["FillAlreadySettled", "F1", "I1"])
        self.assertEqual(self.states("fill-reused")[-1]["record.I3"], NONE)

    def test_zero_identifiers_are_refused_before_any_lookup(self):
        self.assertEqual([c["error"] for c in self.calls("zero-id")], [["ZeroId"]] * 2)
        for tx in (0, 1):
            self.assertUnchanged("zero-id", tx)
        self.assertEqual(self.calls("malformed")[5]["error"], ["ZeroId"])  # zero fill

    # Competition

    def test_only_the_first_successor_of_p0_commits(self):
        for name, winner, loser, head in (("compete-a-first", "I1", "I2", HEAD_I1), ("compete-b-first", "I2", "I1", HEAD_I2)):
            with self.subTest(name):
                self.assertEqual(self.calls(name)[0]["returned"], ["Settled", 1])
                self.assertUnchanged(name, 1)
                self.assertEqual(self.calls(name)[1]["error"], ["StaleParent", "P0", head])
                state = self.states(name)[-1]
                self.assertBalances(state, DONE | {"head": head, "sequence": 1, "record." + loser: NONE})
                self.assertEqual(state["record." + winner][:2], ["Settled", 1])
        state = self.states("compete-attempt")[-1]
        self.assertBalances(state, DONE | {"head": HEAD_I1, "sequence": 1})
        self.assertEqual(state["record.I2"][:3], ["Rejected", 0, ["StaleParent", "P0", HEAD_I1]])

    def test_a_refreshed_parent_cannot_spend_the_units_again(self):
        self.assertUnchanged("compete-refreshed", 1)
        self.assertEqual(self.calls("compete-refreshed")[1]["error"], ["InsufficientBalance", "Sam", 0, 100])
        self.assertBalances(self.states("compete-refreshed")[-1], DONE)

    def test_an_allowance_is_not_a_reservation(self):
        self.assertUnchanged("unreserved-spend")
        self.assertEqual(self.calls("unreserved-spend")[0]["error"], ["InsufficientBalance", "Sam", 60, 100])
        self.assertBalances(self.states("unreserved-spend")[-1], P0 | {"Sam.units": 60, "Kim.units": 40})

    # Lost acknowledgement

    def test_lost_acknowledgement_is_recovered_without_a_second_transfer(self):
        unseen, resend, retry = self.calls("lost-ack")
        pending, committed, after_resend, after_retry = self.states("lost-ack")
        self.assertEqual((pending["record.I1"], committed["record.I1"]), (NONE, SETTLED))  # recovery by query
        self.assertEqual((unseen["status"], unseen["nonce"]), ("success", [1, 2]))
        self.assertEqual((resend["status"], resend["reason"]), ("not-executed", "Transaction(NonceTooLow { tx: 1, state: 2 })"))
        self.assertEqual((resend["nonce"], resend["frames"]), ([2, 2], []))
        self.assertEqual((retry["returned"], retry["nonce"]), (["Settled", 1], [2, 3]))
        self.assertGreaterEqual(retry["gas_used"], 21000)
        self.assertBalances(after_retry, DONE)
        self.assertTrue(committed == after_resend == after_retry)

    # Failures that must not become dispositions

    def test_attempt_propagates_failures_outside_the_allowlist(self):
        for name, reason in (("attempt-overflow", ["Panic", 0x11]), ("attempt-mute", ["empty"])):
            with self.subTest(name):
                self.assertUnchanged(name)
                self.assertEqual(self.calls(name)[0]["error"], reason)
                self.assertEqual(self.states(name)[-1]["record.I1"], NONE)
        self.assertEqual(self.calls("malformed")[6]["error"], ["WrongPolicy"])

    def test_starved_attempt_stays_retryable(self):
        self.assertUnchanged("attempt-starved", 0, 0, 1)
        starved, funded = self.calls("attempt-starved")
        self.assertEqual((starved["status"], starved["error"]), ("revert", ["empty"]))
        self.assertIn("OutOfGas", starved["calls"][1]["result"])
        self.assertEqual(funded["returned"], ["Settled", 1])

    def test_exceptional_halt_consumes_the_whole_limit(self):
        self.assertUnchanged("halt")
        call, = self.calls("halt")
        self.assertEqual((call["status"], call["reason"], call["gas_used"]), ("halt", "OutOfGas(Basic)", 40000))

    def test_malformed_instructions_are_refused(self):
        self.assertEqual([c["error"][0] for c in self.calls("malformed")],
                         ["WrongDomain", "WrongPolicy", "WrongPolicy", "WrongAsset", "InvalidAmount", "ZeroId", "WrongPolicy"])
        self.assertBalances(self.states("malformed")[-1], P0 | {"record.I1": NONE})

    # Comparisons

    def test_toy_model_agrees_on_balances_and_differs_where_reported(self):
        start, a, b = toy.State(), toy.Intent("I1"), toy.Intent("I2")
        done, _ = toy.apply(start, 0, a)
        dear = toy.replace(a, unit_pence=1001)
        for name, state, args, status in (
                ("success", start, dict(cmd=a, parent=0), "committed"),
                ("cash-frozen", start, dict(cmd=a, parent=0, fault="between"), "aborted"),
                ("cash-short", start, dict(cmd=dear, parent=0), "aborted"),
                ("tick-19", start, dict(cmd=a, parent=0, now=19), "committed"),
                ("tick-20", start, dict(cmd=a, parent=0, now=20), "unauthorised"),
                ("revoked", start, dict(cmd=a, parent=0, allowed=False), "unauthorised"),
                ("duplicate", done, dict(cmd=a, parent=0, now=25), "duplicate"),
                ("changed-terms", done, dict(cmd=toy.replace(a, unit_pence=900), parent=1), "id-conflict"),
                ("compete-a-first", done, dict(cmd=b, parent=0), "stale"),
                ("compete-refreshed", done, dict(cmd=b, parent=1), "invalid"),
                ("lost-ack", start, dict(cmd=a, parent=0, fault="after"), "reply-lost")):
            with self.subTest(name):
                got, said = toy.apply(state, **args)
                self.assertEqual(said, status)
                self.assertBalances(self.states(name)[-1], {"Bea.units": got.buyer_units, "Bea.pence": got.buyer_pence,
                    "Sam.units": got.seller_units, "Sam.pence": got.seller_pence, "sequence": got.height})
        # The toy accepts two inputs the contract refuses.
        self.assertEqual(toy.apply(start, 0, toy.Intent(""))[1], "committed")
        partial = toy.apply(start, 0, toy.Intent("I1", units=50))[0]
        self.assertEqual(toy.apply(partial, 1, toy.Intent("I3", units=50))[1], "committed")  # it has no fill ID

    def test_offline_keccak_matches_the_library_on_every_scenario_preimage(self):
        library = json.loads((ROOT / "evidence/S06/pyevm.json").read_text())["keccak"]
        self.assertEqual(harness.keccak_summary(harness.keccak), library[1:])

    def test_second_engine_agrees(self):
        if "DVP_RESULTS" in os.environ:
            self.skipTest("py-evm comparison covers the committed traces only")
        other = json.loads((ROOT / "evidence/S06/pyevm.json").read_text())["transactions"]
        ours = {f"{name}/{n}/{t['label']}": [t["status"], t.get("gas_used", 0), t["nonce"][1],
                                              harness.effects(t.get("created", t.get("output")), t.get("logs", []))]
                for name, run in self.runs.items() for n, t in enumerate(run["txs"])}
        self.assertEqual(ours, other)

    @unittest.skipUnless(os.environ.get("DVP_RUNNER"), "set DVP_RUNNER to replay the committed traces")
    def test_live_replay_is_identical(self):
        self.assertEqual(harness.run(os.environ["DVP_RUNNER"]), harness.raw())


if __name__ == "__main__":
    unittest.main()
