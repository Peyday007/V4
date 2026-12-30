"""Synthetic full native aggregate projection; non-cohort money stays context."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_CURRENT_REVISION, G3_ISOLATED_03AF_REVISION, KINDS,
    prepare_g3_cohort_review, review_g3_cohort_evidence, review_g3_money_exports,
)
from test_execution_workbench_g3 import setup, money_export, money_row
from test_execution_workbench_cohort import fixture

NON_COHORT = dict(CAPITAL_IN=9000000,CAPITAL_OUT=1000000,
                  PIPELINE_AGREED=9999999,PIPELINE_RELEASED=1234567)
REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)


def setup_case(rev, case):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    if case=="separate":
        scope["bindings"][1]["opportunity_id"]="opp-three"
    plan=prepare_g3_cohort_review(p,e,d,scope)
    q=next(x for x in plan["source_requests"] if x["function"]=="entriesOfKinds")
    _,_,_,rows=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    rows=[money_row("cost","COST",200),money_row("late","COST",500,created="2027-01-02T10:00:00Z")]
    ex=money_export(q,rows)
    def run(export=None):
        return review_g3_cohort_evidence(p,e,d,scope,[ex],[],[],[],records,project_total_export=export)
    c=next(t["scope"]["owner_coverage"] for t in run()["review_tasks"] if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
    t=c["project_total_request"]
    data=dict(request_id=t["request_id"],source_revision=t["revision"],source_blob=t["blob"],
              project_id=t["project_id"],currency=t["currency"],cutoff=t["cutoff"],
              captured_at="2027-01-02T12:00:00Z",claimed_complete_as_of=True)
    def review(totals):
        payload=dict(data,totals_by_kind=totals)
        return run(dict(payload,export_fingerprint=_fingerprint(payload)))
    return review,(p,e,d,scope,q)


class NativeProjectTotalKinds(unittest.TestCase):
    def test_known_native_full_aggregates_are_context_only(self):
        for rev in REVISIONS:
            for case in ("shared","separate"):
                review,_=setup_case(rev,case)
                for totals in ({"COST":300},{k:300 if k=="COST" else 0 for k in KINDS}):
                    baseline=review(totals)
                    for extra in [*({k:v} for k,v in NON_COHORT.items()),NON_COHORT]:
                        with self.subTest(rev=rev,case=case,extra=extra,full=len(totals)>1):
                            r=review(dict(totals,**extra))
                            t=r["project_cost_total_review"]
                            b=baseline["project_cost_total_review"]
                            self.assertEqual(t["supplied_totals_by_kind"],dict(totals,**extra))
                            self.assertEqual(t["non_cohort_cash_context_by_kind"],extra)
                            self.assertEqual(t["kind_reviews"],b["kind_reviews"])
                            self.assertEqual(t["asserted_context_contradiction"],b["asserted_context_contradiction"])
                            self.assertEqual(t.get("missing_project_cost_kinds"),b.get("missing_project_cost_kinds"))
                            changed={key for key in r if r[key]!=baseline[key]}
                            self.assertEqual(changed,{"project_cost_total_review","review_tasks",
                                                      "cohort_evidence_review_fingerprint"})
                            self.assertEqual([(t["action"],t["consumer_unit_ids"]) for t in r["review_tasks"]],
                                             [(t["action"],t["consumer_unit_ids"]) for t in baseline["review_tasks"]])
                            self.assertFalse(t["unit_cost_completeness_proven"])
                            self.assertFalse(t["unit_allocations_proven"])
                            self.assertFalse(r["actual_receipts_authenticated"])
                            self.assertFalse(r["best_proven"])
                            self.assertFalse(r["execution_authorized"])

    def test_non_cohort_only_does_not_hide_unknown_costs(self):
        for rev in REVISIONS:
            review,_=setup_case(rev,"shared")
            result=review(NON_COHORT)
            t=result["project_cost_total_review"]
            self.assertEqual(set(t["missing_project_cost_kinds"]),{"COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED"})
            self.assertEqual(t["kind_reviews"]["COST"]["project_total_cents"],None)
            self.assertIn("PROJECT_COST_KINDS_OMITTED",t["history_review_reasons"])
            self.assertFalse(t["unit_cost_completeness_proven"])

    def test_unknown_unsound_and_unit_scope_rejected(self):
        for rev in REVISIONS:
            review,(p,e,d,scope,q)=setup_case(rev,"shared")
            self.assertNotIn("CAPITAL_IN",q["args"][0]["kinds"])
            for extra in ({"FUTURE_UNKNOWN_KIND":1},{"CAPITAL_IN":-1},{"PIPELINE_AGREED":True},
                          {"CAPITAL_OUT":2**53},{"PIPELINE_RELEASED":0.5}):
                with self.subTest(rev=rev,extra=extra),self.assertRaises(ValueError):
                    review(dict(COST=300,**extra))
            for kind in NON_COHORT:
                with self.subTest(rev=rev,kind=kind),self.assertRaises(ValueError):
                    review_g3_money_exports(p,e,d,scope,[money_export(q,[money_row("outside",kind,1)])],[])
