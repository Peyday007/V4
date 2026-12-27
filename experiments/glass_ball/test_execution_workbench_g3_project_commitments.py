"""Synthetic project-wide commitment owner projection, no actual obligations."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence,G3_CURRENT_REVISION
from execution_workbench_cli import dispatch
from test_execution_workbench_g3_revision import fixture,export
from test_execution_workbench_g3_commitment_cost import commitment,cost
from test_execution_workbench_g3_project_rows import project_rows

def setup(scoped=None):
    p,e,c,s=fixture();s=dict(s,source_revision=G3_CURRENT_REVISION)
    plan=prepare_g3_cohort_review(p,e,c,s)
    q=next(x for x in plan["source_requests"] if x["function"]=="listCommitments")
    journey=[] if scoped is None else [export(q,scoped)]
    return (p,e,c,s,[],[],journey,[],[]),q

def broader(args,rows,**changes):
    result=review_g3_cohort_evidence(*args)
    scope=next(x for x in result["review_tasks"] if x["action"]=="RECONCILE_PROJECT_SHARED_COSTS")["scope"]["owner_coverage"]
    q=scope["commitment_owner_projection"]
    ex=dict(request_id=q["existing_request_id"],owner_projection_id=q["owner_projection_id"],
        source_revision=q["revision"],source_blob=q["blob"],cutoff=q["cutoff"],
        captured_at="2026-12-26T00:00:00Z",claimed_complete_history=False,rows=rows)
    ex.update(changes)
    return dict(ex,export_fingerprint=_fingerprint(ex))

class ProjectCommitments(unittest.TestCase):
    def check(self,r):
        x=r["project_commitment_review"]
        for field in ("actual_receipts_authenticated","historical_obligations_closed","unit_allocations_proven","execution_authorized"):
            self.assertFalse(x[field])
        self.assertFalse(r["best_proven"]);self.assertFalse(x["native_reader_executed"])
        self.assertTrue(x["existing_reader_request_id_reused"]);self.assertFalse(x["reader_invocation_reuse_proven"])
        self.assertEqual(len([q for q in r["source_requests"] if q["function"]=="listCommitments"]),1)
        return x

    def task(self,r):
        return [t for t in r["review_tasks"] if t["action"]=="RECONCILE_PROJECT_COMMITMENT_SCOPE"]

    def test_unattributed_and_other_scope_remain_explicit_all_units(self):
        args,q=setup()
        rows=[commitment(id="unmapped",opportunityId=None,state="HELD",spentCents=None,settledAt=None),
              commitment(id="other",opportunityId="other_opp",state="HELD",spentCents=None,settledAt=None)]
        r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,rows))
        x=self.check(r)
        self.assertEqual([t["status"] for t in x["row_reviews"]],
            ["UNATTRIBUTED_PROJECT_COMMITMENT_SCOPE_REVIEW","OTHER_OPPORTUNITY_COMMITMENT_SCOPE_REVIEW"])
        self.assertEqual([t["consumer_unit_ids"] for t in self.task(r)],[["fixture_a","fixture_b"]]*2)
        self.assertEqual(r["journey_review"]["row_reviews"],[])

    def test_project_only_settled_uses_already_supplied_unattributed_cost(self):
        args,q=setup()
        co=commitment(opportunityId=None)
        r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,[co]),
            project_row_export=project_rows(args,[cost(opportunityId=None)]))
        self.check(r)
        t=next(x for x in r["review_tasks"] if x["action"]=="REVIEW_G3_COMMITMENT_SETTLEMENT_COST")
        self.assertEqual(t["consumer_unit_ids"],["fixture_a","fixture_b"])
        self.assertEqual(t["scope"]["status"],"EXACT_NATIVE_SETTLEMENT_COST_CONTEXT_REVIEW_REQUIRED")
        self.assertFalse(t["scope"]["historical_obligation_closed"])
        self.assertEqual(t["scope"]["native_key_candidates"][0]["allocation_status"],"PROJECT_SCOPE_NOT_ALLOCATED")

    def test_exact_snapshot_dedup_and_different_time_mutable_history(self):
        c=commitment();args,q=setup([c])
        r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,[c]))
        self.assertEqual(self.check(r)["duplicate_scoped_commitment_ids"],["fixture_commitment"])
        self.assertEqual(self.task(r),[])
        self.assertEqual(len([t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_COMMITMENT_SETTLEMENT_COST"]),1)
        earlier=commitment(state="HELD",spentCents=None,settledAt=None,updatedAt="2026-12-23T12:00:00Z")
        r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,[earlier],captured_at="2026-12-24T00:00:00Z"))
        self.assertEqual(self.check(r)["row_reviews"][0]["status"],"MUTABLE_SNAPSHOT_HISTORY_RECONCILIATION_REQUIRED")
        self.assertNotEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")

    def test_immutable_disagreement_same_capture_and_missing_complete_hold(self):
        c=commitment();args,q=setup([c])
        for row in (dict(c,amountCents=200),dict(c,spentCents=55)):
            r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,[row]))
            self.assertTrue(self.check(r)["asserted_context_contradiction"])
            self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        r=review_g3_cohort_evidence(*args,project_commitment_export=broader(args,[commitment(id="missing")]))
        self.assertEqual(self.check(r)["row_reviews"][0]["status"],"MISSING_FROM_ASSERTED_COMPLETE_SCOPED_COMMITMENT_PROJECTION")
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")

    def test_exact_projection_binding_and_cli(self):
        args,q=setup();ex=broader(args,[commitment(opportunityId=None)])
        keys=("packet","experiment","design","g3_scope","money_exports","allocations","journey_exports","event_exports","records")
        env=dict(zip(keys,args),operation="review_g3_cohort_evidence",project_commitment_export=ex)
        self.assertEqual(dispatch(env),review_g3_cohort_evidence(*args,project_commitment_export=ex))
        for changes in (dict(owner_projection_id="wrong"),dict(request_id="wrong"),dict(source_blob="wrong"),dict(claimed_complete_history=True),
                        dict(rows=[commitment(currency="EUR")]),dict(rows=[commitment(),commitment()]),
                        dict(rows=[commitment(privatePurpose="not allowed")])):
            bad=dict(ex,**changes);bad["export_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="export_fingerprint"})
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                review_g3_cohort_evidence(*args,project_commitment_export=bad)

if __name__=="__main__":unittest.main()
