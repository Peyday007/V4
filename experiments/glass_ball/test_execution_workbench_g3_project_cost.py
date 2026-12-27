"""Controlled project cost coverage routing, never actual scope receipts."""
import unittest
from execution_workbench_g3 import review_g3_cohort_evidence, G3_CURRENT_REVISION, G3_REVISION
from test_execution_workbench_g3_revision import fixture

def invoke(revision, bindings):
    p,e,c,s=fixture()
    s=dict(s,source_revision=revision,bindings=bindings(s["bindings"]))
    result=review_g3_cohort_evidence(p,e,c,s,[],[],[],[],[])
    task=next(t for t in result["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
    return result,task

class ProjectCostRouting(unittest.TestCase):
    def check_hold(self,result,task):
        self.assertEqual(task["consumer_unit_ids"],["fixture_a","fixture_b"])
        for field in ("actual_receipts_authenticated","assignment_authenticated","best_proven",
                      "commercial_failure_attributed","execution_authorized"):
            self.assertFalse(result[field])

    def test_current_project_aggregate_asof_and_bounded_rows_not_completeness(self):
        r,t=invoke(G3_CURRENT_REVISION,lambda b:b)
        c=t["scope"]["owner_coverage"]
        self.assertEqual(c["status"],"OWNER_PROJECT_SCOPE_RECONCILIATION_REQUIRED")
        self.assertEqual(c["project_total_request"]["function"],"totalsByKind")
        self.assertEqual(c["project_total_request"]["args"],
            [dict(projectId="fixture_project",currency="USD",asOf="2026-12-25T00:00:00Z")])
        self.assertFalse(c["project_total_request"]["unit_allocation_proven"])
        self.assertEqual(c["bounded_row_context"]["args"],[dict(projectId="fixture_project",currency="USD",limit=2000)])
        self.assertFalse(c["bounded_row_context"]["complete_history_proven"])
        self.assertFalse(c["bounded_row_context"]["execute_by_default"])
        q=next(q for q in r["source_requests"] if q["function"]=="listCommitments")
        self.assertEqual(c["commitment_owner_projection"]["existing_request_id"],q["request_id"])
        self.assertTrue(c["commitment_owner_projection"]["reuse_existing_reader_invocation"])
        self.assertEqual(c["mapped_unit_ids"],["fixture_a"])
        self.assertEqual(c["unmapped_unit_ids"],["fixture_b"])
        self.check_hold(r,t)

    def test_legacy_no_asof_request_does_not_silently_change_revision(self):
        r,t=invoke(G3_REVISION,lambda b:b)
        c=t["scope"]["owner_coverage"]
        self.assertEqual(c["status"],"LEGACY_NATIVE_AS_OF_UNAVAILABLE_OWNER_ARCHIVE_REQUIRED")
        self.assertIsNone(c["project_total_request"])
        self.assertEqual(c["bounded_row_context"]["revision"],G3_REVISION)
        self.assertFalse(c["bounded_row_context"]["complete_history_proven"])
        self.check_hold(r,t)

    def test_unknown_units_do_not_trigger_broad_project_read(self):
        r,t=invoke(G3_CURRENT_REVISION,lambda b:[])
        c=t["scope"]["owner_coverage"]
        self.assertEqual(c["status"],"UNIT_IDENTITY_REQUIRED_BEFORE_PROJECT_SCOPE_REQUESTS")
        self.assertEqual(c["unmapped_unit_ids"],["fixture_a","fixture_b"])
        self.assertIsNone(c["project_total_request"]);self.assertIsNone(c["bounded_row_context"])
        self.assertIsNone(c["commitment_owner_projection"])
        self.assertEqual(r["source_requests"],[])
        self.check_hold(r,t)

    def test_two_mapped_opportunities_still_one_project_commitment_reader(self):
        r,t=invoke(G3_CURRENT_REVISION,lambda b:b+[dict(unit_id="fixture_b",opportunity_id="fixture_opp_other",
            binding_receipt_id="fixture_other_binding",contact_action_ids=[])])
        c=t["scope"]["owner_coverage"]
        self.assertEqual(len([q for q in r["source_requests"] if q["function"]=="listCommitments"]),1)
        self.assertEqual(c["mapped_unit_ids"],["fixture_a","fixture_b"])
        self.assertEqual(c["unmapped_unit_ids"],[])
        self.assertEqual(c["commitment_owner_projection"]["mapped_opportunity_ids"],["fixture_opp","fixture_opp_other"])
        self.assertTrue(c["commitment_owner_projection"]["unattributed_or_shared_scope_reconciliation_required"])
        self.check_hold(r,t)

if __name__=="__main__":unittest.main()
