"""Synthetic owner-scoped cost row reconciliation; no cash claims."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import review_g3_cohort_evidence,G3_REVISION
from execution_workbench_cli import dispatch
from test_execution_workbench_g3_project_totals import setup,aggregate
from test_execution_workbench_g3_revision import row,export

def project_rows(args,rows,**changes):
    initial=review_g3_cohort_evidence(*args)
    q=next(t for t in initial["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")["scope"]["owner_coverage"]["bounded_row_context"]
    ex=export(q,rows)
    ex.update(claimed_complete_history=False,**changes)
    ex["export_fingerprint"]=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
    return ex

def extra(id,amount,opp=None,**kw):
    return row(id=id,kind="COST",amountCents=amount,opportunityId=opp,
               occurredAt="2026-12-24T12:00:00Z",idempotencyKeySha256="9"*64,**kw)

class ProjectCostRows(unittest.TestCase):
    def test_union_deduplicates_preserves_no_sale_and_unknown_scope(self):
        args,q=setup()
        original=args[4][0]["rows"][0]
        ex=project_rows(args,[original,extra("shared",45),extra("other",20,"other_opp")])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":175}),project_row_export=ex)
        review=r["project_cost_row_review"]
        self.assertEqual(review["duplicate_scoped_row_ids"],["fixture_cost"])
        self.assertEqual(review["additional_at_cutoff_raw_cents_by_kind"]["COST"],65)
        self.assertEqual(r["project_cost_total_review"]["kind_reviews"]["COST"]["unreconciled_project_minus_visible_cents"],10)
        tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_PROJECT_COST_ROW_SCOPE"]
        self.assertEqual({t["scope"]["row_id"] for t in tasks},{"shared","other"})
        self.assertTrue(all(t["consumer_unit_ids"]==["fixture_a","fixture_b"] for t in tasks))
        self.assertEqual(r["money_review"],review_g3_cohort_evidence(*args)["money_review"])
        for k in ("unit_cost_completeness_proven","unit_allocations_proven","actual_receipts_authenticated","execution_authorized"):
            self.assertFalse(review[k])
        self.assertFalse(r["best_proven"])

    def test_same_id_different_projection_never_double_counts_and_holds(self):
        args,q=setup()
        original=args[4][0]["rows"][0]
        ex=project_rows(args,[dict(original,amountCents=250)])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":500}),project_row_export=ex)
        self.assertTrue(r["project_cost_row_review"]["asserted_context_contradiction"])
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        self.assertIsNone(r["conditional_comparison"])
        self.assertIsNone(r["project_cost_total_review"]["kind_reviews"]["COST"]["unreconciled_project_minus_visible_cents"])

    def test_additional_known_cost_exceeds_asserted_aggregate_and_late_kept_outside_cutoff(self):
        args,q=setup()
        ex=project_rows(args,[extra("known",60),extra("late",500,createdAt="2026-12-25T01:00:00Z")])
        r=review_g3_cohort_evidence(*args,project_total_export=aggregate(q,{"COST":150}),project_row_export=ex)
        self.assertEqual(r["project_cost_total_review"]["kind_reviews"]["COST"]["unreconciled_project_minus_visible_cents"],-10)
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
        late=next(x for x in r["project_cost_row_review"]["row_reviews"] if x["row_id"]=="late")
        self.assertFalse(late["included_at_cutoff"])
        self.assertEqual(late["amount_cents"],500)

    def test_missing_mapped_row_in_asserted_complete_history_is_disputed(self):
        args,q=setup()
        ex=project_rows(args,[extra("missing_known_scope",40,"fixture_opp")])
        r=review_g3_cohort_evidence(*args,project_row_export=ex)
        self.assertTrue(r["project_cost_row_review"]["asserted_context_contradiction"])
        self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")

    def test_partial_scope_and_native_safe_sum_controls(self):
        args,q=setup()
        scoped=export(next(x for x in review_g3_cohort_evidence(*args)["source_requests"]
            if x["function"]=="entriesOfKinds"),args[4][0]["rows"])
        scoped["claimed_complete_history"]=False
        scoped["export_fingerprint"]=_fingerprint({k:v for k,v in scoped.items() if k!="export_fingerprint"})
        args=(*args[:4],[scoped],*args[5:])
        ex=project_rows(args,[extra("missing_known_scope",2**53-1,"fixture_opp"),extra("shared",2**53-1)])
        r=review_g3_cohort_evidence(*args,project_row_export=ex,project_total_export=aggregate(q,{"COST":2**53-1}))
        review=r["project_cost_row_review"]
        self.assertFalse(review["asserted_context_contradiction"])
        self.assertEqual(review["row_reviews"][0]["status"],"MAPPED_OPPORTUNITY_ROW_NOT_IN_SCOPED_EXPORT")
        self.assertEqual(review["unsafe_additional_raw_sum_kinds"],["COST"])
        check=r["project_cost_total_review"]["kind_reviews"]["COST"]
        self.assertEqual(check["visible_context_status"],"VISIBLE_RAW_SUM_OUTSIDE_NATIVE_SAFE_RANGE")
        self.assertIsNone(check["unreconciled_project_minus_visible_cents"])

    def test_intake_exact_bounded_projection_only_and_cli(self):
        args,q=setup();ex=project_rows(args,[extra("shared",45)])
        keys=("packet","experiment","design","g3_scope","money_exports","allocations","journey_exports","event_exports","records")
        env=dict(zip(keys,args),operation="review_g3_cohort_evidence",project_row_export=ex)
        self.assertEqual(dispatch(env),review_g3_cohort_evidence(*args,project_row_export=ex))
        for changes in ({"request_id":"wrong"},{"source_revision":G3_REVISION},{"source_blob":"wrong"},{"claimed_complete_history":True},
                        {"rows":[extra("shared",45),extra("shared",45)]},{"rows":[dict(extra("shared",45),projectId="other")]},
                        {"rows":[dict(extra("shared",45),kind="SETTLEMENT")]},{"rows":[dict(extra("shared",45),currency="EUR")]},
                        {"rows":[dict(extra("shared",45),privateNote="not permitted")]}):
            bad=dict(ex,**changes)
            bad["export_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="export_fingerprint"})
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                review_g3_cohort_evidence(*args,project_row_export=bad)

if __name__=="__main__":unittest.main()
