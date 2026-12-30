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


class PartialOutcomeTransitionTests(unittest.TestCase):
    def review_transition(self,p,e,d,before_complete,before_partial,after_complete,after_partial):
        from execution_workbench_partial_outcomes import review,review_completion_transition
        original=review(p,e,d,before_complete,before_partial,observed_through=END)
        return review_completion_transition(p,e,d,before_complete,before_partial,original["partial_outcome_review_fingerprint"],
                                            after_complete,after_partial,observed_through=END)

    def test_completion_matches_cutoff_context_without_dropping_prior_unknowns_or_chronology(self):
        from execution_workbench_partial_outcomes import review
        from execution_workbench_cli import dispatch
        p,e,d,rows=case()
        before=[partial("c2","control",claim("paid_costs","2.00","old-cost"),
            claim("customer_payments","1","early",START),claim("complaints",None,"old-unknown"))]
        original=review(p,e,d,rows[:1],before,observed_through=END)
        out=self.review_transition(p,e,d,rows[:1],before,rows,[])
        self.assertEqual(out["prior_review"],original)
        self.assertEqual(out["current_review"]["complete_record_count"],4)
        unit=next(r for r in out["unit_transitions"] if r["unit_id"]=="c2")
        self.assertEqual(unit["transition"],"PARTIAL_TO_COMPLETE_ASSERTION")
        self.assertEqual({r["field"]:r["status"] for r in unit["prior_assertion_reviews"]},
            {"paid_costs":"MATCHES_CURRENT_CUTOFF_ASSERTION_CONTEXT","customer_payments":"OTHER_SNAPSHOT_CONTEXT_ONLY",
             "complaints":"PREVIOUS_UNKNOWN_NOW_ASSERTED"})
        self.assertEqual(unit["prior_receipts_absent_from_current"],["early","old-cost","old-unknown"])
        self.assertEqual(out["review_route"],"INDEPENDENT_OUTCOME_TRANSITION_REVIEW_REQUIRED")
        self.assertIsNone(out["conditional_comparison"])
        self.assertFalse(out["actual_receipts_authenticated"])
        env=dict(operation="review_partial_outcome_transition",packet=p,experiment=e,design=d,
            prior_complete_records=rows[:1],prior_partial_records=before,
            expected_prior_review_fingerprint=original["partial_outcome_review_fingerprint"],
            current_complete_records=rows,current_partial_records=[],observed_through=END)
        self.assertEqual(dispatch(env),out)
        for t in out["review_tasks"]:
            spec={k:v for k,v in t.items() if k!="task_id"}
            self.assertEqual(t["task_id"],_fingerprint({"design":d["design_fingerprint"],
                "prior_review":original["partial_outcome_review_fingerprint"],"task":spec}))

    def test_new_complete_record_does_not_silently_choose_one_prior_conflicting_assertion(self):
        p,e,d,rows=case()
        before=[partial("c2","control",claim("paid_costs","2","a"),claim("paid_costs","3","b"),
                        claim("reliability","MET","r"))]
        after=copy.deepcopy(rows);after[1]["reliability"]="UNKNOWN"
        out=self.review_transition(p,e,d,[],before,after,[])
        u=next(r for r in out["unit_transitions"] if r["unit_id"]=="c2")
        self.assertEqual([x["status"] for x in u["prior_assertion_reviews"]],
            ["MATCHES_CURRENT_CUTOFF_ASSERTION_CONTEXT","CUTOFF_DECLARATION_DIFFERS","PREVIOUS_ASSERTION_NOW_UNKNOWN"])
        self.assertTrue(u["material_difference"])
        self.assertTrue(out["retained_reconciliation_required"])
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_DIFFERENCES")
        self.assertIsNone(out["conditional_comparison"])
        self.assertTrue(any(t["action"]=="REVIEW_RETAINED_PRIOR_CONFLICTS" for t in out["review_tasks"]))

    def test_changed_removed_complete_records_and_cross_snapshot_references_remain_visible(self):
        p,e,d,rows=case()
        before=[partial("v1","variant",claim("paid_costs","8","old-v1"))]
        after=[dict(rows[0],paid_costs="3",receipt_ids=["old-v1"]),rows[3]]
        out=self.review_transition(p,e,d,rows[:2],before,after,[])
        by={u["unit_id"]:u for u in out["unit_transitions"]}
        self.assertEqual(by["c1"]["transition"],"COMPLETE_ASSERTION_CHANGED")
        self.assertEqual(by["c1"]["prior_complete_record"],rows[0])
        self.assertEqual(by["c1"]["current_complete_record"],after[0])
        self.assertEqual(by["c2"]["transition"],"PREVIOUS_COMPLETE_RECORD_REMOVED")
        self.assertEqual(by["v1"]["transition"],"PREVIOUS_PARTIAL_CONTEXT_REMOVED")
        self.assertEqual(out["receipt_transition_reviews"][0]["receipt_id"],"old-v1")
        self.assertEqual(out["receipt_transition_reviews"][0]["status"],"CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE_REVIEW")
        self.assertEqual(out["current_review"]["missing_complete_record_count"],2)
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_DIFFERENCES")

    def test_continued_partial_conflict_and_expected_prior_pin(self):
        from execution_workbench_partial_outcomes import review,review_completion_transition
        p,e,d,rows=case()
        before=[partial("c2","control",claim("paid_costs","1.234","prior"),claim("reliability","UNKNOWN","unk"))]
        after=[partial("c2","control",claim("paid_costs","1.233","current"),claim("reliability","MET","new"))]
        original=review(p,e,d,[],before,observed_through=END)
        args=(p,e,d,[],before,original["partial_outcome_review_fingerprint"],[],after)
        out=review_completion_transition(*args,observed_through=END)
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_DIFFERENCES")
        self.assertEqual(out["current_review"]["partial_record_count"],1)
        from decimal import localcontext
        with localcontext() as ctx:
            ctx.prec=1
            self.assertEqual(review_completion_transition(*args,observed_through=END),out)
        for altered in (("0"*64,before),(original["partial_outcome_review_fingerprint"],after)):
            with self.assertRaises(ValueError):
                review_completion_transition(p,e,d,[],altered[1],altered[0],[],after,observed_through=END)

    def test_many_assertions_link_one_current_cutoff_context_not_cartesian_copies(self):
        p,e,d,rows=case()
        before=[partial("c2","control",*[claim("paid_costs","2.00","prior-"+str(i)) for i in range(120)])]
        after=[partial("c2","control",*[claim("paid_costs","2","current-"+str(i)) for i in range(120)])]
        out=self.review_transition(p,e,d,[],before,[],after)
        u=next(r for r in out["unit_transitions"] if r["unit_id"]=="c2")
        context=u["current_cutoff_contexts"]["paid_costs"]
        self.assertEqual(len(context["assertions"]),120)
        self.assertEqual(context["distinct_concrete_value_count"],1)
        self.assertEqual(context["context_fingerprint"],_fingerprint({k:v for k,v in context.items() if k!="context_fingerprint"}))
        self.assertEqual(len(u["prior_assertion_reviews"]),120)
        self.assertTrue(all(r["current_cutoff_context_fingerprint"]==context["context_fingerprint"]
                            and r["status"]=="MATCHES_CURRENT_CUTOFF_ASSERTION_CONTEXT"
                            and "current_cutoff_context" not in r for r in u["prior_assertion_reviews"]))
        self.assertFalse(u["material_difference"])


class ExplicitUnknownNumericOutcomeTests(unittest.TestCase):
    def test_all_numeric_partial_unknowns_have_exact_receipt_and_no_zero_or_consistency_inference(self):
        from execution_workbench_partial_outcomes import review
        from execution_workbench_cohort import MONEY_FIELDS
        p,e,d,rows=case()
        fields=(*MONEY_FIELDS,"customer_payments","human_minutes")
        raw=[partial("c2","control",*[claim(k,None,"ref-"+k) for k in fields],
                     claim("sale_status","PAID","sale"))]
        out=review(p,e,d,rows[:1],raw,observed_through=END)
        u=next(u for u in out["units"] if u["unit_id"]=="c2")
        self.assertEqual(out["eligible_count"],4)
        for k in fields:
            f=u["fields"][k]
            self.assertEqual(f["status"],"UNKNOWN_CUTOFF_CONTEXT")
            self.assertEqual(f["distinct_concrete_cutoff_value_count"],0)
            self.assertTrue(f["explicit_unknown_cutoff_assertion"])
            self.assertEqual(f["assertions"][0]["assertion"]["receipt_ids"],["ref-"+k])
            self.assertIsNone(f["assertions"][0]["assertion"]["value"])
            self.assertIn(k,u["unresolved_cutoff_fields"])
        self.assertFalse(u["cutoff_consistency_issues"])
        self.assertIsNone(out["conditional_comparison"])
        self.assertTrue(any(t["action"]=="COMPLETE_MISSING_OR_UNRESOLVED_FIELDS" and
                            set(fields)<=set(t["scope"]["fields"]) for t in out["review_tasks"]))

    def test_mixed_unknown_known_zero_distinct_and_complete_gate_unchanged(self):
        from execution_workbench_partial_outcomes import review
        p,e,d,rows=case()
        raw=[partial("c2","control",claim("paid_costs",None,"unknown"),claim("paid_costs","0","zero"),
                     claim("human_minutes",None,"unknown-minutes"),claim("human_minutes",0,"zero-minutes"))]
        out=review(p,e,d,[],raw,observed_through=END)
        u=next(u for u in out["units"] if u["unit_id"]=="c2")
        for k in ("paid_costs","human_minutes"):
            self.assertEqual(u["fields"][k]["status"],"ASSERTED_AND_UNKNOWN_CUTOFF_CONTEXT")
            self.assertEqual(u["fields"][k]["distinct_concrete_cutoff_value_count"],1)
        for k in ("paid_costs","human_minutes","customer_payments"):
            with self.assertRaises(ValueError):review(p,e,d,[dict(rows[0],**{k:None})],[],observed_through=END)
        for field,value in (("paid_costs","UNKNOWN"),("paid_costs",False),("human_minutes","0"),("compliance",None)):
            with self.assertRaises(ValueError):review(p,e,d,[],[partial("c2","control",claim(field,value,"invalid"))],observed_through=END)

    def test_known_to_explicit_unknown_and_unknown_to_complete_preserve_original_context(self):
        from execution_workbench_partial_outcomes import review,review_completion_transition
        p,e,d,rows=case()
        def trans(before,after_complete,after_partial):
            fp=review(p,e,d,[],before,observed_through=END)["partial_outcome_review_fingerprint"]
            return review_completion_transition(p,e,d,[],before,fp,after_complete,after_partial,observed_through=END)
        unknown=[partial("c2","control",claim("paid_costs",None,"unknown-money"),claim("human_minutes",None,"unknown-work"))]
        known=[partial("c2","control",claim("paid_costs","2","money"),claim("human_minutes",3,"work"))]
        out=trans(known,[],unknown);u=next(u for u in out["unit_transitions"] if u["unit_id"]=="c2")
        self.assertEqual({r["status"] for r in u["prior_assertion_reviews"]},{"PREVIOUS_ASSERTION_NOW_UNKNOWN"})
        self.assertTrue(out["retained_reconciliation_required"])
        out=trans(unknown,rows,[]);u=next(u for u in out["unit_transitions"] if u["unit_id"]=="c2")
        self.assertEqual({r["status"] for r in u["prior_assertion_reviews"]},{"PREVIOUS_UNKNOWN_NOW_ASSERTED"})
        self.assertEqual(set(u["prior_receipts_absent_from_current"]),{"unknown-money","unknown-work"})
        self.assertFalse(out["retained_reconciliation_required"])
        self.assertFalse(out["actual_receipts_authenticated"])


class OutcomeHistoryTests(unittest.TestCase):
    @staticmethod
    def snapshot(complete=(),partials=()):
        return dict(complete_records=list(complete),partial_records=list(partials))

    def first_and_append(self,p,e,d,snapshots):
        from execution_workbench_partial_outcomes import review_outcome_history
        result=review_outcome_history(p,e,d,snapshots[:1],observed_through=END)
        for n in range(2,len(snapshots)+1):
            result=review_outcome_history(p,e,d,snapshots[:n],observed_through=END,
                                          expected_prior_history_fingerprint=result["history_fingerprint"])
        return result

    def test_earlier_conflict_cannot_disappear_when_third_snapshot_matches_second(self):
        from execution_workbench_partial_outcomes import review_completion_transition,review
        p,e,d,rows=case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","a"),claim("paid_costs","3","b"))])
        b=self.snapshot(complete=rows)
        out=self.first_and_append(p,e,d,[a,b,b])
        self.assertTrue(out["retained_reconciliation_required"])
        self.assertEqual(out["review_route"],"RECONCILE_RETAINED_OUTCOME_HISTORY")
        self.assertIsNone(out["conditional_comparison"])
        self.assertEqual(len(out["snapshot_order"]),3)
        self.assertEqual(len(out["snapshot_records"]),2)
        self.assertEqual(out["snapshot_order"][1],out["snapshot_order"][2])
        self.assertTrue(out["transition_records"][out["transition_order"][0]]["retained_reconciliation_required"])
        self.assertFalse(out["transition_records"][out["transition_order"][1]]["retained_reconciliation_required"])
        self.assertTrue(any(t["action"]=="REVIEW_RETAINED_OUTCOME_HISTORY_TASK" and
                            t["scope"]["original_action"]=="RECONCILE_CONFLICTING_CUTOFF_ASSERTIONS" for t in out["review_tasks"]))
        repeated=review_completion_transition(p,e,d,rows,[],review(p,e,d,rows,[],observed_through=END)["partial_outcome_review_fingerprint"],
                                              rows,[],observed_through=END)
        compact=out["transition_records"][out["transition_order"][1]]
        self.assertEqual(compact,{k:v for k,v in repeated.items() if k not in ("prior_review","current_review")})
        self.assertFalse(out["best_proven"]);self.assertFalse(out["execution_authorized"])

    def test_nonadjacent_receipt_move_retains_all_exact_snapshot_positions(self):
        p,e,d,rows=case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","old-ref"))])
        b=self.snapshot(complete=rows)
        later=copy.deepcopy(rows);later[2]["receipt_ids"]=["old-ref"]
        c=self.snapshot(complete=later)
        out=self.first_and_append(p,e,d,[a,b,c])
        self.assertTrue(out["retained_reconciliation_required"])
        self.assertFalse(any(out["transition_records"][rid]["retained_reconciliation_required"] for rid in out["transition_order"]))
        ref=out["cross_history_receipt_reviews"][0]
        self.assertEqual(ref["receipt_id"],"old-ref")
        self.assertEqual({r["unit_id"] for r in ref["contexts"]},{"c2",later[2]["unit_id"]})
        self.assertEqual({tuple(out["snapshot_positions"][r["snapshot_id"]]) for r in ref["contexts"]},{(0,),(2,)})
        self.assertTrue(any(t["action"]=="RECONCILE_OUTCOME_HISTORY_RECEIPT_SCOPE" for t in out["review_tasks"]))
        self.assertFalse(ref["receipt_authenticated"])

    def test_prefix_exact_and_unique_snapshot_review_calls_and_cli(self):
        from execution_workbench_partial_outcomes import review_outcome_history
        import execution_workbench_partial_outcomes as module
        from unittest.mock import patch
        from execution_workbench_cli import dispatch
        p,e,d,rows=case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs",None,"unknown"))])
        b=self.snapshot(complete=rows)
        first=self.first_and_append(p,e,d,[a,b])
        args=(p,e,d,[a,b,b])
        with patch.object(module,"review",wraps=module.review) as counted:
            out=review_outcome_history(*args,observed_through=END,expected_prior_history_fingerprint=first["history_fingerprint"])
            self.assertEqual(counted.call_count,2)
        self.assertEqual(out["prior_history_fingerprint"],first["history_fingerprint"])
        env=dict(operation="review_outcome_history",packet=p,experiment=e,design=d,snapshots=[a,b,b],
            observed_through=END,expected_prior_history_fingerprint=first["history_fingerprint"])
        self.assertEqual(dispatch(env),out)
        self.assertFalse(out["retained_reconciliation_required"])
        self.assertEqual(out["review_route"],"INDEPENDENT_OUTCOME_HISTORY_REVIEW_REQUIRED")
        for altered in ([b,a,b],[a,a,b],[b,b]):
            with self.assertRaises(ValueError):review_outcome_history(p,e,d,altered,observed_through=END,
                expected_prior_history_fingerprint=first["history_fingerprint"])
        for invalid in ([],[a]*65,[a,b]):
            with self.assertRaises(ValueError):review_outcome_history(p,e,d,invalid,observed_through=END)
        with self.assertRaises(ValueError):review_outcome_history(p,e,d,[a],observed_through=END,expected_prior_history_fingerprint="0"*64)
        mutated=copy.deepcopy(out);mutated["snapshot_records"][out["snapshot_order"][0]]["partial_records"][0]["assertions"][0]["value"]="0"
        self.assertIsNone(a["partial_records"][0]["assertions"][0]["value"])


    def test_adjacent_and_nonadjacent_reference_work_reuses_one_global_task(self):
        p,e,d,rows=case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","shared"))])
        mid=copy.deepcopy(rows);mid[2]["receipt_ids"]=["shared"]
        b=self.snapshot(complete=mid)
        out=self.first_and_append(p,e,d,[a,b,b])
        global_tasks=[t for t in out["review_tasks"] if t["action"]=="RECONCILE_OUTCOME_HISTORY_RECEIPT_SCOPE"]
        self.assertEqual(len(global_tasks),1)
        links=global_tasks[0]["scope"]["original_pair_tasks"]
        previous=[t for t in out["transition_records"][out["transition_order"][0]]["review_tasks"]
                  if t["action"]=="RECONCILE_CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE"]
        self.assertEqual([r["original_task_id"] for r in links],[t["task_id"] for t in previous])
        self.assertEqual(out["snapshot_positions"][out["snapshot_order"][1]],[1,2])
        self.assertFalse(any(t["scope"].get("original_action")=="RECONCILE_CROSS_SNAPSHOT_OUTCOME_RECEIPT_SCOPE"
                             for t in out["review_tasks"]))

    def test_repeated_identical_conflicting_snapshot_keeps_exact_pair_task(self):
        p,e,d,rows=case()
        a=self.snapshot(partials=[partial("c2","control",claim("paid_costs","2","shared")),
                                  partial("v1","variant",claim("paid_costs","3","shared"))])
        out=self.first_and_append(p,e,d,[a,a])
        self.assertTrue(out["retained_reconciliation_required"])
        self.assertEqual(len(out["snapshot_records"]),1)
        task=next(t for t in out["review_tasks"] if t["action"]=="RECONCILE_OUTCOME_HISTORY_RECEIPT_SCOPE")
        self.assertEqual(len(task["scope"]["original_pair_tasks"]),1)
        self.assertEqual(set(task["consumer_unit_ids"]),{"c2","v1"})
