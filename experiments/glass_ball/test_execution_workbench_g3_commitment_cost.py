"""Synthetic native commitment/cost cross-source reconciliation."""
import unittest
from hashlib import sha256
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence,G3_CURRENT_REVISION,G3_REVISION
from test_execution_workbench_g3_revision import fixture,export,row

def commitment(**changes):
    return dict(dict(id="fixture_commitment",projectId="fixture_project",opportunityId="fixture_opp",
        amountCents=100,currency="USD",state="SETTLED",spentCents=60,
        settledAt="2026-12-24T12:00:00Z",releasedAt=None,createdAt="2026-12-23T12:00:00Z",
        updatedAt="2026-12-24T12:00:00Z",idempotencyKeySha256="7"*64),**changes)

def cost(**changes):
    return row(**dict(dict(id="fixture_cost",kind="COST",amountCents=60,
        commitmentId="fixture_commitment",idempotencyKeySha256=sha256(b"settle:fixture_commitment").hexdigest(),
        occurredAt="2026-12-24T12:00:00Z",createdAt="2026-12-24T12:00:00Z"),**changes))

def invoke(c,rows,*,revision=G3_CURRENT_REVISION,complete=True,project_rows=None):
    p,e,d,s=fixture();s=dict(s,source_revision=revision)
    plan=prepare_g3_cohort_review(p,e,d,s)
    mq=next(r for r in plan["source_requests"] if r["function"]=="entriesOfKinds")
    cq=next(r for r in plan["source_requests"] if r["function"]=="listCommitments")
    me=export(mq,rows);me["claimed_complete_history"]=complete
    me["export_fingerprint"]=_fingerprint({k:v for k,v in me.items() if k!="export_fingerprint"})
    args=(p,e,d,s,[me],[],[export(cq,[c])],[],[])
    if project_rows is None:return review_g3_cohort_evidence(*args)
    from test_execution_workbench_g3_project_rows import project_rows as bounded
    return review_g3_cohort_evidence(*args,project_row_export=bounded(args,project_rows))

class CommitmentCost(unittest.TestCase):
    def task(self,r):
        t=next(t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_COMMITMENT_SETTLEMENT_COST")
        self.assertFalse(t["scope"]["unit_cost_completeness_proven"])
        self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["best_proven"])
        self.assertFalse(r["execution_authorized"])
        return t["scope"]

    def test_exact_partial_spend_not_full_hold_or_double_cost(self):
        for revision in (G3_CURRENT_REVISION,G3_REVISION):
            r=invoke(commitment(),[cost()],revision=revision);t=self.task(r)
            self.assertEqual(t["status"],"EXACT_NATIVE_SETTLEMENT_COST_CONTEXT_REVIEW_REQUIRED")
            self.assertEqual(t["spent_cents"],60);self.assertEqual(t["held_cents"],100)
            self.assertEqual([x["row_id"] for x in t["native_key_candidates"]],["fixture_cost"])
            self.assertFalse(t["historical_obligation_closed"])

    def test_missing_native_cost_not_unrelated_cost_or_zero(self):
        r=invoke(commitment(),[cost(idempotencyKeySha256="8"*64)],complete=False);t=self.task(r)
        self.assertEqual(t["status"],"NATIVE_COST_NOT_SUPPLIED_OWNER_REVIEW_REQUIRED")
        self.assertEqual(t["native_key_candidates"],[])
        self.assertEqual(t["other_linked_cost_row_ids"],["fixture_cost"])
        self.assertNotEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")

    def test_exact_key_wrong_amount_or_link_holds(self):
        for changes in (dict(amountCents=100),dict(commitmentId="other"),dict(kind="SETTLEMENT")):
            r=invoke(commitment(),[cost(**changes)]);t=self.task(r)
            self.assertEqual(t["status"],"NATIVE_SETTLEMENT_COST_CONTEXT_CONTRADICTION")
            self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
            self.assertIsNone(r["conditional_comparison"])

    def test_zero_spend_not_global_zero_and_actual_key_conflict(self):
        r=invoke(commitment(spentCents=0),[]);t=self.task(r)
        self.assertEqual(t["status"],"ZERO_SPEND_ASSERTED_NO_NATIVE_COST_EXPECTED_REVIEW")
        r=invoke(commitment(spentCents=0),[cost()]);t=self.task(r)
        self.assertEqual(t["status"],"NATIVE_SETTLEMENT_COST_CONTEXT_CONTRADICTION")

    def test_late_state_and_cost_never_backfilled(self):
        r=invoke(commitment(settledAt="2026-12-25T12:00:00Z",updatedAt="2026-12-25T12:00:00Z"),
                 [cost(amountCents=100,occurredAt="2026-12-25T12:00:00Z",createdAt="2026-12-25T12:00:00Z")]);t=self.task(r)
        self.assertEqual(t["status"],"HISTORICAL_COMMITMENT_STATE_OR_COST_CUTOFF_REVIEW_REQUIRED")
        self.assertNotEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")

    def test_reuse_exact_already_supplied_project_rows_without_unit_allocation(self):
        r=invoke(commitment(),[],complete=False,project_rows=[cost()]);t=self.task(r)
        self.assertEqual(t["status"],"EXACT_NATIVE_SETTLEMENT_COST_CONTEXT_REVIEW_REQUIRED")
        self.assertEqual(t["native_key_candidates"][0]["allocation_status"],"PROJECT_SCOPE_NOT_ALLOCATED")
        self.assertEqual(r["money_review"]["row_count"],0)
        r=invoke(commitment(),[cost()],project_rows=[cost()]);t=self.task(r)
        self.assertEqual(len(t["native_key_candidates"]),1)
        self.assertEqual(t["status"],"EXACT_NATIVE_SETTLEMENT_COST_CONTEXT_REVIEW_REQUIRED")

    def test_duplicate_key_candidates_held_and_other_hold_not_inferred_as_paid(self):
        r=invoke(commitment(),[cost(),cost(id="fixture_cost_duplicate")]);t=self.task(r)
        self.assertEqual(t["status"],"NATIVE_SETTLEMENT_COST_CONTEXT_CONTRADICTION")
        self.assertEqual(len(t["native_key_candidates"]),2)
        r=invoke(commitment(state="HELD",spentCents=None,settledAt=None,updatedAt="2026-12-23T12:00:00Z"),[cost()]);t=self.task(r)
        self.assertEqual(t["status"],"NONSETTLED_STATE_NATIVE_COST_REVIEW_REQUIRED")
        self.assertFalse(t["historical_obligation_closed"])

if __name__=="__main__":unittest.main()
