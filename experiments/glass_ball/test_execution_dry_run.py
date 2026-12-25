"""Controlled fixture exercises; no simulated status is an actual receipt."""
import copy
import hashlib
import unittest
from test_execution_intake import ledger, raw, sha
from test_execution_evidence import alternative, question
import execution_evidence as ev
try:
    import execution_dry_run as d
except ImportError:
    d = None


class ReferralDryRun(unittest.TestCase):
    def setUp(self):
        self.b = raw(ledger())
        self.alts = [alternative("old", "prior.example"), alternative("new", "new.example")]
        self.qs = [question("old_access", "old", "permissions"),
                   question("old_pay", "old", "payment", ["old_access"]),
                   question("new_access", "new", "permissions")]
        req = ev.prepare_review(self.b, "venue", expected_ledger_sha256=sha(self.b),
                                alternatives=self.alts, questions=self.qs)
        self.case = {"alternatives": self.alts, "questions": self.qs,
                     "review": {"request_fingerprint": req["request_fingerprint"],
                                "reviewed_at": "2026-12-25T23:00:00Z", "decisions": []}}
        self.at = "2026-12-26T00:00:00Z"

    def plan(self):
        self.assertIsNotNone(d, "dry-run and root work adapter missing")
        return d.prepare_dry_run(self.b, "venue", self.case, expected_ledger_sha256=sha(self.b), as_of=self.at)

    def event(self, n, unit="a", alt="old", request="request", effect="ACKNOWLEDGED", **gate_overrides):
        gates = {g: "FIXTURE_PASS" for g in ("plan", "owner_action", "operator_access", "territory",
                 "channel_attribution", "attribution_window", "data_permission", "not_suppressed", "current_terms", "no_prior_registration")}
        gates.update(gate_overrides)
        return {"event_id": "fixture_event_"+str(n), "request_id": "fixture_"+request,
                "operator_id": "fixture_operator", "unit_id": "fixture_unit_"+unit,
                "alternative_id": alt, "gates": gates, "fixture_effect": effect}

    def run_events(self, events, plan=None):
        plan = self.plan() if plan is None else plan
        return d.run_fixture(self.b, "venue", self.case, expected_ledger_sha256=sha(self.b), as_of=self.at,
                             scenario={"protocol": "goal5_referral_fixture_v1",
                                       "blueprint_fingerprint": plan["blueprint_fingerprint"], "events": events})

    def test_actual_source_work_is_separate_pending_roots_no_business_effects(self):
        p = self.plan()
        self.assertEqual([x["question_id"] for x in p["root_work_items"]], ["old_access", "new_access"])
        self.assertEqual([x["source_urls"] for x in p["root_work_items"]],
                         [["https://prior.example/terms"], ["https://new.example/terms"]])
        self.assertEqual(p["actual_status"], "HOLD_MISSING_AUTHENTICATED_PLAN_AND_PERMISSIONS")
        self.assertEqual(len(p["all_levers"]), 19)
        self.assertIsNone(p["actual_comparison"])
        self.assertFalse(p["execution_authorized"])

    def test_existing_collector_reads_only_one_root_own_exact_lead(self):
        p = self.plan()
        work = p["root_work_items"][0]
        accesses = []
        class Reader:
            def read(_, item, parse):
                accesses.append(item["url"])
                return "Controlled fixture, not a provider term. " * 20
        out = d.collect_root(self.b, "venue", self.case, expected_ledger_sha256=sha(self.b),
                             as_of=self.at, work_fingerprint=work["work_fingerprint"],
                             reader=Reader())
        self.assertEqual(accesses, ["https://prior.example/terms"])
        self.assertEqual(len(out["pages"]), 1)
        self.assertEqual(out["pages"][0]["text_sha256"],
                         hashlib.sha256(("Controlled fixture, not a provider term. "*20).encode()).hexdigest())
        self.assertEqual(out["question_id"], "old_access")
        self.assertFalse(out["independent_review_authenticated"])
        self.assertFalse(out["execution_authorized"])
        with self.assertRaises(ValueError):
            d.collect_root(self.b, "venue", self.case, expected_ledger_sha256=sha(self.b),
                           as_of=self.at, work_fingerprint="a"*64, reader=Reader())
        self.assertEqual(len(accesses), 1)

    def test_unknown_permissions_or_suppression_holds_even_supplied_ack(self):
        out = self.run_events([self.event(1, operator_access="UNKNOWN"),
                              self.event(2, unit="b", request="other", not_suppressed="FIXTURE_DENIED")])
        self.assertEqual([r["status"] for r in out["trace"]], ["GATE_HOLD","GATE_HOLD"])
        self.assertEqual(out["fixture_attempts"], 0)
        self.assertIn("operator_access",out["trace"][0]["held_gates"])
        self.assertIn("not_suppressed",out["trace"][1]["held_gates"])
        self.assertEqual(out["external_effects"], 0)
        self.assertIsNone(out["actual_cleared_cash"])

    def test_same_event_replay_new_request_duplicate_cross_program_and_ack_retry_hold(self):
        a = self.event(1)
        out = self.run_events([a,a,self.event(2,request="different"),
                              self.event(3,alt="new",request="cross"),self.event(4)])
        self.assertEqual([r["status"] for r in out["trace"]],
                         ["FIXTURE_ACKNOWLEDGED","EXACT_EVENT_REPLAY","DUPLICATE_UNIT_HOLD",
                          "CROSS_PROGRAM_UNIT_REVIEW","ALREADY_ACKNOWLEDGED"])
        self.assertEqual(out["fixture_attempts"], 1)
        self.assertEqual(out["external_effects"], 0)
        self.assertFalse(out["best_proven"])

    def test_retry_only_known_no_effect_with_current_gate_recheck_and_cap(self):
        out=self.run_events([self.event(1,effect="NO_EFFECT"),
                            self.event(2,effect="ACKNOWLEDGED",current_terms="UNKNOWN"),
                            self.event(3,effect="NO_EFFECT"),self.event(4)])
        self.assertEqual([r["status"] for r in out["trace"]],
                         ["FIXTURE_NO_EFFECT","GATE_HOLD","FIXTURE_NO_EFFECT","RETRY_LIMIT_HOLD"])
        self.assertEqual(out["fixture_attempts"], 2)
        out=self.run_events([self.event(1,effect="NO_EFFECT"),self.event(2)])
        self.assertEqual(out["trace"][1]["status"],"FIXTURE_ACKNOWLEDGED")
        self.assertEqual(out["fixture_attempts"],2)

    def test_unknown_effect_holds_same_key_and_changed_id_no_auto_retry(self):
        out=self.run_events([self.event(1,effect="AMBIGUOUS"),self.event(2),
                            self.event(3,request="new_key")])
        self.assertEqual([r["status"] for r in out["trace"]],
                         ["FIXTURE_AMBIGUOUS","RECONCILIATION_HOLD","DUPLICATE_UNIT_HOLD"])
        self.assertEqual(out["fixture_attempts"],1)
        self.assertTrue(out["trace"][1]["human_review_required"])

    def test_window_denial_and_ambiguous_replay_keep_exception(self):
        a=self.event(1, effect="AMBIGUOUS")
        out=self.run_events([a,a,self.event(2,unit="b",request="b",attribution_window="FIXTURE_DENIED")])
        self.assertEqual(out["trace"][1]["status"], "EXACT_EVENT_REPLAY")
        self.assertTrue(out["trace"][1]["human_review_required"])
        self.assertEqual(out["trace"][2]["status"], "GATE_HOLD")
        self.assertIn("attribution_window",out["trace"][2]["held_gates"])
        self.assertEqual(out["fixture_attempts"],1)

    def test_request_substitution_and_duplicate_event_mutation_refused(self):
        a=self.event(1)
        out=self.run_events([a,self.event(2,unit="changed")])
        self.assertEqual(out["trace"][1]["status"],"REQUEST_ID_CONFLICT")
        changed=copy.deepcopy(a); changed["fixture_effect"]="NO_EFFECT"
        with self.assertRaises(ValueError): self.run_events([a,changed])
        changed=copy.deepcopy(a); changed["operator_id"]="real_person"
        with self.assertRaises(ValueError): self.run_events([changed])
        changed=copy.deepcopy(a); changed["gates"]["plan"]="PASS"
        with self.assertRaises(ValueError): self.run_events([changed])
        p=self.plan();p["blueprint_fingerprint"]="a"*64
        with self.assertRaises(ValueError): self.run_events([a],plan=p)
