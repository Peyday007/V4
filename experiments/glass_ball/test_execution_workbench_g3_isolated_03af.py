"""Synthetic compatibility against the exact independently owned G3 source pin."""
import copy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_REVISION, G3_CURRENT_REVISION, G3_DEPLOYED_CONTRACT_REVISIONS,
    prepare_g3_cohort_review, review_g3_money_exports, review_g3_journey_exports,
    review_g3_cohort_evidence,
)
from test_execution_workbench_cohort import fixture
from test_execution_workbench_g3 import setup, money_row, money_export, alloc

REV = "7a00ef0589cb271ce1a5e78d0ad851514b5a616c"
BLOBS = {
    "entriesOfKinds": "4e49eef13f0ad2b85ed9a2dc245b6696eb4e3cdd",
    "actionsFor": "1f29b76ec63ee8e193de04a2361e778e08a8047c",
    "observationsFor": "da25caf3c28411138619257bfedc644d1203893e",
    "agreementsFor": "da25caf3c28411138619257bfedc644d1203893e",
    "listInvoices": "303552cf7063d678915bfdebf118dadff5b31b8c",
    "fulfillmentsForOpportunity": "9dedd549230443e894baa569b801f89ada33d438",
    "fulfillmentEvents": "9dedd549230443e894baa569b801f89ada33d438",
    "listCommitments": "738b89983666beace6fa31ac85ac0c96bc312967",
}


class IsolatedG3Compatibility(unittest.TestCase):
    def test_exact_pins_for_distinct_bindings_and_history(self):
        p,e,_,d,g3=setup()
        separate=copy.deepcopy(g3)
        separate["bindings"][1]["opportunity_id"]="opp-three"
        for old in (g3,separate,dict(project_id=g3["project_id"],bindings=[])):
            with self.subTest(bindings=old["bindings"]):
                plan=prepare_g3_cohort_review(p,e,d,dict(old,source_revision=REV))
                baseline=prepare_g3_cohort_review(p,e,d,old)
                self.assertEqual(len(plan["source_requests"]),len(baseline["source_requests"]))
                self.assertEqual([(u["unit_id"],u["binding_status"]) for u in plan["units"]],
                                 [(u["unit_id"],u["binding_status"]) for u in baseline["units"]])
                for q in plan["source_requests"]:
                    self.assertEqual(q["revision"],REV)
                    self.assertEqual(q["blob"],BLOBS[q["function"]])
                    if q["function"]=="entriesOfKinds":
                        self.assertNotIn("asOf",q["args"][0])
                for rev in (G3_REVISION,G3_CURRENT_REVISION,*G3_DEPLOYED_CONTRACT_REVISIONS):
                    previous=prepare_g3_cohort_review(p,e,d,dict(old,source_revision=rev))
                    self.assertFalse({q["request_id"] for q in previous["source_requests"]}&
                                     {q["request_id"] for q in plan["source_requests"]})
                self.assertFalse(plan["execution_authorized"])
                self.assertFalse(plan["actual_receipts_authenticated"])
        scope=dict(g3,source_revision=REV)
        plan=prepare_g3_cohort_review(p,e,d,scope)
        q=next(q for q in plan["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
        at="2026-12-26T07:00:00.123-05:00"
        ful=dict(id="ful",projectId="fixture-project",opportunityId="opp-one",agreementId="agr",
                 kind="PERSON",createdAt=at,updatedAt=at)
        r=review_g3_journey_exports(p,e,d,scope,[money_export(q,[ful])],[])
        self.assertEqual(r["row_reviews"][0]["projection"],ful)
        ev=r["dependent_event_requests"][0]
        self.assertEqual((ev["revision"],ev["blob"],ev["args"]),(REV,BLOBS["fulfillmentEvents"],["ful"]))
        self.assertFalse(r["best_proven"])

    def test_asof_context_retains_unknowns_and_late_money(self):
        p,e,_,d,g3=setup()
        scope=dict(g3,source_revision=REV)
        plan=prepare_g3_cohort_review(p,e,d,scope)
        _,_,_,rows=fixture()
        records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        def review(**kwargs):
            return review_g3_cohort_evidence(p,e,d,scope,[],[],[],[],records,**kwargs)
        r=review()
        c=next(t["scope"]["owner_coverage"] for t in r["review_tasks"]
               if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
        q=c["project_total_request"]
        self.assertEqual(q["args"],[dict(projectId="fixture-project",currency="USD",asOf=e["closes_at"])])
        self.assertEqual((q["revision"],q["blob"]),(REV,BLOBS["entriesOfKinds"]))
        self.assertEqual(c["commitment_owner_projection"]["blob"],BLOBS["listCommitments"])
        self.assertEqual(c["bounded_row_context"]["args"][0]["limit"],2000)
        self.assertFalse(c["unit_cost_completeness_proven"])
        self.assertFalse(c["bounded_row_context"]["complete_history_proven"])
        self.assertFalse(r["best_proven"])
        self.assertFalse(r["execution_authorized"])
        prior=prepare_g3_cohort_review(p,e,d,g3)
        previous=next(q for q in prior["source_requests"] if q["function"]=="entriesOfKinds")
        m=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
        rows=[money_row("settled","SETTLEMENT",8000,ref="ref",
                        occurred="2026-12-26T07:00:00.123-05:00",
                        available="2026-12-26T13:00:02.100+01:00"),
              money_row("late","REFUND",500,created="2027-01-02T10:00:00Z")]
        ex=money_export(m,rows); allocations=[alloc("settled","c1",8000),alloc("late","c1",500)]
        actual=review_g3_money_exports(p,e,d,scope,[ex],allocations)
        by={v["row_id"]:v for v in actual["row_reviews"]}
        self.assertEqual(by["settled"]["flags"],[])
        self.assertIn("LATE_RECORDED_CORRECTION_REVIEW",by["late"]["flags"])
        self.assertFalse(actual["actual_receipts_authenticated"])
        for key,value in (("source_revision",G3_CURRENT_REVISION),("source_blob",previous["blob"])):
            bad=dict(ex,**{key:value});bad.pop("export_fingerprint")
            bad["export_fingerprint"]=_fingerprint(bad)
            with self.assertRaises(ValueError):
                review_g3_money_exports(p,e,d,scope,[bad],allocations)

    def test_exact_asof_export_intake_and_scope_reconciliation(self):
        p,e,_,d,g3=setup()
        scope=dict(g3,source_revision=REV)
        plan=prepare_g3_cohort_review(p,e,d,scope)
        m=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds")
        _,_,_,rows=fixture()
        records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        money=money_export(m,[money_row("old-cost","COST",200),
                              money_row("late-cost","COST",500,created="2027-01-02T10:00:00Z")])
        def review(export=None):
            return review_g3_cohort_evidence(p,e,d,scope,[money],[],[],[],records,project_total_export=export)
        c=next(t["scope"]["owner_coverage"] for t in review()["review_tasks"]
               if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
        q=c["project_total_request"]
        data=dict(request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
                  project_id=q["project_id"],currency=q["currency"],cutoff=q["cutoff"],
                  captured_at="2027-01-02T12:00:00Z",claimed_complete_as_of=True,
                  totals_by_kind={"COST":300})
        def export(data):
            return dict(data,export_fingerprint=_fingerprint(data))
        r=review(export(data))
        totals=r["project_cost_total_review"]
        cost=totals["kind_reviews"]["COST"]
        self.assertEqual(cost["scoped_at_cutoff_raw_cents"],200)
        self.assertEqual(cost["excluded_late_row_ids"],["late-cost"])
        self.assertEqual(cost["unreconciled_project_minus_scoped_cents"],100)
        self.assertIn("PROJECT_COST_KINDS_OMITTED",totals["history_review_reasons"])
        self.assertFalse(totals["actual_receipts_authenticated"])
        self.assertFalse(totals["unit_cost_completeness_proven"])
        self.assertFalse(r["best_proven"])
        for key,value in (("source_revision",G3_CURRENT_REVISION),("source_blob","wrong"),("request_id","wrong")):
            with self.assertRaises(ValueError):
                review(export(dict(data,**{key:value})))
