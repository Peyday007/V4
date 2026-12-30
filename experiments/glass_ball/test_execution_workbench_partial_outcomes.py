"""Synthetic controls: partial outcome knowledge is never a complete record."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_cohort import design
from test_execution_workbench_cohort import fixture,END,START


def case():
    p,e,o,rows=fixture();o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
    d=design(p,e,**o)
    rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
    return p,e,d,rows


def claim(field,value,ref,at=END):
    return dict(field=field,value=value,receipt_ids=[ref],as_of=at)


def partial(unit,arm,*claims):
    return dict(unit_id=unit,arm=arm,assertions=list(claims))


class PartialOutcomeTests(unittest.TestCase):
    def test_partial_values_preserved_without_inventing_complete_records(self):
        from execution_workbench_partial_outcomes import review
        from execution_workbench_cli import dispatch
        p,e,d,rows=case();complete=rows[:1]
        raw=[partial("c2","control",claim("paid_costs","2.00","cost"),
            claim("paid_costs","2","cost-copy"),claim("sale_status","NO_SALE","sale"),
            claim("complaints",None,"unknown-complaints"),claim("reliability","UNKNOWN","unknown-reliability"))]
        orig=copy.deepcopy(raw)
        out=review(p,e,d,complete,raw,observed_through=END)
        by={r["unit_id"]:r for r in out["units"]}
        self.assertEqual(out["eligible_count"],4)
        self.assertEqual(out["complete_record_count"],1)
        self.assertEqual(out["partial_record_count"],1)
        self.assertEqual(out["missing_complete_record_count"],3)
        self.assertEqual(by["c2"]["fields"]["paid_costs"]["status"],"ASSERTED_CUTOFF_VALUE_UNVERIFIED")
        self.assertEqual([x["assertion"]["value"] for x in by["c2"]["fields"]["paid_costs"]["assertions"]],["2.00","2"])
        self.assertIn("settled_receipts",by["c2"]["missing_cutoff_fields"])
        self.assertIn("complaints",by["c2"]["unresolved_cutoff_fields"])
        self.assertIn("reliability",by["c2"]["unresolved_cutoff_fields"])
        self.assertEqual(by["v1"]["status"],"NO_OUTCOME_CONTEXT")
        self.assertFalse(out["actual_receipts_authenticated"]);self.assertFalse(out["execution_authorized"])
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(raw,orig)
        env=dict(operation="review_partial_cohort_outcomes",packet=p,experiment=e,design=d,
            complete_records=complete,partial_records=raw,observed_through=END)
        self.assertEqual(dispatch(env),out)
        for t in out["review_tasks"]:
            task={k:v for k,v in t.items() if k!="task_id"}
            self.assertEqual(t["task_id"],_fingerprint({"design":d["design_fingerprint"],"task":task}))

    def test_different_snapshots_not_conflicting_cutoff_and_same_cutoff_conflicts_preserved(self):
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        raw=[partial("v1","variant",
            claim("customer_payments","1","prior",START),
            claim("customer_payments","50","gross"),
            claim("customer_payments","60","late","2027-01-02T00:00:00Z"),
            claim("paid_costs","3","cost-a"),claim("paid_costs","4","cost-b"),
            claim("reliability","MET","rel"),claim("reliability","UNKNOWN","rel-unknown"),
            claim("human_minutes",3,"prior-minutes",START))]
        out=review(p,e,d,[],raw,observed_through=END)
        unit=next(r for r in out["units"] if r["unit_id"]=="v1")
        self.assertEqual(unit["fields"]["customer_payments"]["status"],"ASSERTED_CUTOFF_VALUE_UNVERIFIED")
        self.assertEqual([x["window_status"] for x in unit["fields"]["customer_payments"]["assertions"]],
                         ["BEFORE_CUTOFF","AT_CUTOFF","AFTER_CUTOFF"])
        self.assertEqual(unit["fields"]["paid_costs"]["status"],"CONFLICTING_CUTOFF_VALUES")
        self.assertEqual(unit["fields"]["reliability"]["status"],"ASSERTED_AND_UNKNOWN_CUTOFF_CONTEXT")
        self.assertEqual(unit["fields"]["human_minutes"]["status"],"NO_CUTOFF_ASSERTION")
        self.assertEqual(out["review_route"],"RECONCILE_PARTIAL_OUTCOME_CONTEXT")
        self.assertTrue(any(t["action"]=="REVIEW_NONCUTOFF_ASSERTIONS" for t in out["review_tasks"]))

    def test_cross_unit_and_prior_receipt_references_remain_context(self):
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        raw=[partial("c2","control",claim("paid_costs","3",rows[0]["receipt_ids"][0]),
                     claim("customer_payments","0","shared"),claim("human_minutes",2,"shared"),
                     claim("settled_receipts","0",d["assignment_receipt_id"])),
             partial("v1","variant",claim("paid_costs","3","shared"))]
        out=review(p,e,d,rows[:1],raw,observed_through=END)
        refs={r["receipt_id"]:r for r in out["receipt_reference_reviews"]}
        self.assertEqual(refs[rows[0]["receipt_ids"][0]]["status"],"CROSS_UNIT_OUTCOME_REFERENCE_REVIEW")
        self.assertEqual(refs["shared"]["status"],"CROSS_UNIT_OUTCOME_REFERENCE_REVIEW")
        self.assertEqual(refs[d["assignment_receipt_id"]]["status"],"PREASSIGNMENT_REFERENCE_NOT_OUTCOME_PROOF")
        self.assertEqual(len(refs["shared"]["contexts"]),3)
        self.assertTrue(all(not r["independent_corroboration_proven"] for r in refs.values()))
        tasks=[t for t in out["review_tasks"] if t["action"]=="RECONCILE_OUTCOME_RECEIPT_SCOPE"]
        self.assertEqual(len(tasks),3)

    def test_full_field_assertions_still_do_not_promote_or_clear_missing_outcome(self):
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        row=rows[-1]
        raw=[partial(row["unit_id"],row["arm"],*[claim(k,v,"one-asserted-record")
                    for k,v in row.items() if k not in ("unit_id","arm","complete","receipt_ids")])]
        out=review(p,e,d,rows[:-1],raw,observed_through=END)
        self.assertEqual(out["missing_complete_record_count"],1)
        unit=next(r for r in out["units"] if r["unit_id"]==row["unit_id"])
        self.assertEqual(unit["missing_cutoff_fields"],[])
        self.assertEqual(unit["unresolved_cutoff_fields"],[])
        self.assertEqual(out["review_route"],"COMPLETE_ALL_ELIGIBLE_UNIT_RECORDS")
        self.assertIsNone(out["conditional_comparison"])
        self.assertTrue(any(t["action"]=="VERIFY_WHOLE_RECORD_COMPLETENESS" for t in out["review_tasks"]))
        no_partial=review(p,e,d,rows,[],observed_through=END)
        self.assertEqual(no_partial["missing_complete_record_count"],0)
        self.assertIsNone(no_partial["conditional_comparison"])

    def test_invalid_scope_values_and_overlapping_complete_records_fail_closed(self):
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        bad=[partial("unknown","control",claim("paid_costs","1","ref")),
             partial("c2","variant",claim("paid_costs","1","ref")),
             partial("c1","control",claim("paid_costs","1","ref")),
             partial("c2","control",claim("receipt_ids","1","ref")),
             partial("c2","control",claim("paid_costs",True,"ref")),
             partial("c2","control",claim("paid_costs","-1","ref")),
             partial("c2","control",claim("human_minutes",1.5,"ref")),
             partial("c2","control",claim("sale_status","UNKNOWN","ref")),
             partial("c2","control",dict(claim("paid_costs","1","ref"),receipt_ids=[])),
             partial("c2","control",claim("paid_costs","1","ref","not-a-time"))]
        for row in bad:
            with self.subTest(row=row),self.assertRaises(ValueError):review(p,e,d,rows[:1],[row],observed_through=END)
        with self.assertRaises(ValueError):review(p,e,d,[],[],observed_through=START)


    def test_cutoff_conflict_does_not_depend_on_callers_decimal_precision(self):
        from decimal import localcontext
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        raw=[partial("c2","control",claim("paid_costs","1.234","a"),claim("paid_costs","1.233","b"))]
        ordinary=review(p,e,d,[],raw,observed_through=END)
        with localcontext() as ctx:
            ctx.prec=3
            constrained=review(p,e,d,[],raw,observed_through=END)
        self.assertEqual(ordinary,constrained)
        self.assertEqual(constrained["review_route"],"RECONCILE_PARTIAL_OUTCOME_CONTEXT")
