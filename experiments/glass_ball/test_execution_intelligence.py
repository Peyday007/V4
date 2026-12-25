import copy
import unittest
from decimal import Decimal

import execution_intelligence as e


SCOPE = {
    "plan_id": "example-unqualified",
    "business": "Independent event venue referral coordination",
    "buyer": "Corporate event venue owners paying referral fees",
    "offer": "A completed, eligible corporate event referral",
    "geography": "US, exact local service area not yet verified",
    "channel": "Direct outreach to qualified venue owners",
    "fulfillment": "Introduce qualified organizers to approved venue partner",
    "payment": "Venue commission after customer payment under written terms",
    "objective": "Maximize collected net cash within approved resources",
}


def observations():
    return [
        {"unit_id": "anonymous-001", "arm": "control", "eligible": True, "delivered": True,
         "settled_receipts": "0", "refunds": "0", "incurred_costs": "2", "human_minutes": 0,
         "receipt_ids": ["r1"]},
        {"unit_id": "anonymous-002", "arm": "control", "eligible": True, "delivered": True,
         "settled_receipts": "0", "refunds": "0", "incurred_costs": "2", "human_minutes": 0,
         "receipt_ids": ["r2"]},
        {"unit_id": "anonymous-003", "arm": "variant", "eligible": True, "delivered": True,
         "settled_receipts": "50", "refunds": "10", "incurred_costs": "12", "human_minutes": 5,
         "receipt_ids": ["r3", "r4", "r5"]},
        {"unit_id": "anonymous-004", "arm": "variant", "eligible": True, "delivered": False,
         "settled_receipts": "0", "refunds": "0", "incurred_costs": "2", "human_minutes": 0,
         "receipt_ids": ["r6"]},
    ]


class ExecutionResearchTests(unittest.TestCase):
    def test_full_value_chain_and_dependency_order(self):
        result = e.research_packet(SCOPE, evidence_ids=["known-source-1"])
        rows = {r["lever"]: r for r in result["research"]}
        for lever in ("offer", "buyer", "competitors", "positioning", "price", "trust",
                      "channel", "lead_quality", "message", "followup", "sales", "payment",
                      "onboarding", "fulfillment", "retention", "permissions",
                      "tooling", "human_handoff", "failure_recovery"):
            self.assertIn(lever, rows)
            self.assertTrue(rows[lever]["question"])
            self.assertTrue(rows[lever]["evidence_needed"])
            self.assertFalse(rows[lever]["proven"])
        self.assertIn("offer", rows["message"]["depends_on"])
        self.assertIn("permissions", rows["channel"]["depends_on"])
        self.assertNotIn("message", result["next_research_levers"])
        self.assertEqual(result["retained_evidence_ids"], ["known-source-1"])
        self.assertIn("Corporate event", rows["buyer"]["question"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["best_proven"])

    def test_scope_change_invalidates_packet_experiment(self):
        changed = dict(SCOPE, offer="Different offer")
        self.assertNotEqual(e.research_packet(SCOPE)["scope_fingerprint"],
                            e.research_packet(changed)["scope_fingerprint"])
        plan = e.research_packet(SCOPE)
        experiment = e.experiment_packet(plan, lever="message", control="Pitch A", variant="Pitch B",
                                         assigned={"control": ["anonymous-001", "anonymous-002"],
                                                   "variant": ["anonymous-003", "anonymous-004"]},
                                         starts_at="2026-12-25T10:00:00Z", closes_at="2027-01-05T10:00:00Z")
        with self.assertRaises(ValueError):
            e.compare(e.research_packet(changed), experiment, observations(),
                      observed_through="2027-01-05T10:00:00Z")

    def test_incomplete_mismatched_or_duplicate_receipts_refused(self):
        plan = e.research_packet(SCOPE)
        assignment = {"control": ["anonymous-001", "anonymous-002"],
                      "variant": ["anonymous-003", "anonymous-004"]}
        exp = e.experiment_packet(plan, lever="message", control="Pitch A", variant="Pitch B",
                                  assigned=assignment, starts_at="2026-12-25T10:00:00Z",
                                  closes_at="2027-01-05T10:00:00Z")
        for bad in (observations()[:-1], observations()+[observations()[0]],
                    [dict(row, arm="variant") if i==0 else row for i,row in enumerate(observations())],
                    [dict(row, receipt_ids=[]) if i==0 else row for i,row in enumerate(observations())]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                e.compare(plan, exp, bad, observed_through="2027-01-05T10:00:00Z")
        with self.assertRaises(ValueError):
            e.compare(plan, exp, observations(), observed_through="2026-12-27T10:00:00Z")

    def test_paid_cash_per_assigned_contact_including_refunds_costs_and_nondelivery(self):
        plan = e.research_packet(SCOPE)
        exp = e.experiment_packet(plan, lever="message", control="Pitch A", variant="Pitch B",
                                  assigned={"control": ["anonymous-001", "anonymous-002"],
                                            "variant": ["anonymous-003", "anonymous-004"]},
                                  starts_at="2026-12-25T10:00:00Z",
                                  closes_at="2027-01-05T10:00:00Z")
        result = e.compare(plan, exp, observations(), observed_through="2027-01-05T10:00:00Z")
        self.assertEqual(Decimal(result["arms"]["control"]["net_cash_per_assigned_unit"]), Decimal("-2"))
        self.assertEqual(Decimal(result["arms"]["variant"]["net_cash_per_assigned_unit"]), Decimal("13"))
        self.assertEqual(result["arms"]["variant"]["assigned_count"], 2)
        self.assertEqual(result["arms"]["variant"]["delivered_count"], 1)
        self.assertEqual(result["arms"]["variant"]["human_minutes"], 5)
        self.assertEqual(result["conditional_cash_leader"], "variant")
        self.assertFalse(result["best_proven"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["actual_receipts_authenticated"])
        self.assertFalse(result["commercial_failure_attributed"])

    def test_research_only_no_authority_even_with_receipt_strings(self):
        plan = e.research_packet(SCOPE, evidence_ids=["a", "a", "b"])
        self.assertEqual(plan["retained_evidence_ids"], ["a", "b"])
        self.assertFalse(plan["execution_authorized"])
        with self.assertRaises(ValueError):
            e.research_packet(dict(SCOPE, buyer=""))
        with self.assertRaises(ValueError):
            e.experiment_packet(plan, lever="message", control="A", variant="A",
                                  assigned={"control": ["x"], "variant": ["y"]},
                                  starts_at="2026-12-25T10:00:00Z",
                                  closes_at="2027-01-05T10:00:00Z")
        with self.assertRaises(ValueError):
            e.experiment_packet(plan, lever="message", control="A", variant="B",
                                  assigned={"control": ["x"], "variant": ["x"]},
                                  starts_at="2026-12-25T10:00:00Z",
                                  closes_at="2027-01-05T10:00:00Z")

    def test_tampered_scope_or_experiment_and_nonfinite_values_refused(self):
        plan = e.research_packet(SCOPE)
        exp = e.experiment_packet(plan, lever="message", control="A", variant="B",
                                  assigned={"control": ["anonymous-001", "anonymous-002"],
                                            "variant": ["anonymous-003", "anonymous-004"]},
                                  starts_at="2026-12-25T10:00:00Z",
                                  closes_at="2027-01-05T10:00:00Z")
        tampered = copy.deepcopy(exp)
        tampered["variant"] = "C"
        with self.assertRaises(ValueError):
            e.compare(plan, tampered, observations(), observed_through="2027-01-05T10:00:00Z")
        tampered_plan = copy.deepcopy(plan)
        tampered_plan["scope"]["buyer"] = "Someone else"
        with self.assertRaises(ValueError):
            e.compare(tampered_plan, exp, observations(), observed_through="2027-01-05T10:00:00Z")
        bad = observations()
        bad[0]["settled_receipts"] = "NaN"
        with self.assertRaises(ValueError):
            e.compare(plan, exp, bad, observed_through="2027-01-05T10:00:00Z")


if __name__ == "__main__":
    unittest.main()
