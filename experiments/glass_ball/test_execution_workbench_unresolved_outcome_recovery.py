"""Synthetic matched-cohort recovery oracles; no actual outcome or permission."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_cohort import design, compare, GUARDRAIL_METRICS
from execution_workbench_g3 import review_g3_cohort_records, review_g3_cohort_evidence
from execution_workbench_cli import dispatch
from test_execution_workbench_cohort import fixture, END
from test_execution_workbench_g3 import setup

ORDER=("fulfillment_status","customer_outcome","compliance","reliability","complaints")

def cases():
    """Independent field oracle across three different outcome patterns."""
    for k in ("clustered","dispersed","pending_only","all_known"):
        p,e,o,rows=fixture()
        o["guardrails"]=[dict(metric=x,maximum_regression_per_eligible="0") for x in GUARDRAIL_METRICS]
        o["conversion_basis"]="GROSS_CUSTOMER_PAYMENT"
        rows=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        c1,c2,v1,v2=rows
        v1.update(fulfillment_status="DELIVERED_REJECTED",customer_outcome="NOT_MET",
                  compliance="MET",reliability="MET",complaints=0)
        if k=="clustered":
            c1.update(reliability="FAILED",complaints=1)
            c2.update(compliance="UNKNOWN",complaints=None)
            v1.update(fulfillment_status="DELIVERED_PENDING",customer_outcome="UNKNOWN",
                      compliance="UNKNOWN",reliability="UNKNOWN",complaints=None)
            expected={"c2":["compliance","complaints"],"v1":list(ORDER)}
        elif k=="dispersed":
            c1["complaints"]=None;c2["compliance"]="UNKNOWN"
            v1["customer_outcome"]="UNKNOWN";v2["reliability"]="UNKNOWN"
            expected={"c1":["complaints"],"c2":["compliance"],"v1":["customer_outcome"],"v2":["reliability"]}
        elif k=="pending_only":
            c1.update(sale_status="PAID",customer_payments="5",settled_receipts="5",
                      fulfillment_status="DELIVERED_PENDING",customer_outcome="NOT_MET")
            c2.update(compliance="BREACH",reliability="FAILED",complaints=2)
            v1.update(compliance="BREACH",reliability="FAILED",complaints=4)
            expected={"c1":["fulfillment_status"]}
        else:
            v1.update(compliance="BREACH",reliability="FAILED",complaints=4)
            expected={}
        yield k,p,e,design(p,e,**o),rows,expected

def task_fields(recovery):
    return {t["scope"]["unit_id"]:[f["field"] for f in t["scope"]["unresolved_fields"]] for t in recovery["tasks"]}

class UnresolvedOutcomeRecoveryTests(unittest.TestCase):
    def test_exact_recovery_fields_and_scope_against_independent_oracles(self):
        for name,p,e,d,rows,expected in cases():
            with self.subTest(name=name):
                b=compare(p,e,d,rows,observed_through=END)
                r=compare(p,e,d,rows,observed_through=END,include_unresolved_outcome_recovery=True)
                rec=r["unresolved_outcome_recovery"]
                self.assertEqual({k:v for k,v in r.items() if k!="unresolved_outcome_recovery"},b)
                self.assertEqual(task_fields(rec),expected)
                self.assertEqual(rec["eligible_count"],4)
                self.assertEqual(rec["supplied_record_count"],4)
                self.assertEqual(rec["missing_record_unit_ids"],[])
                self.assertEqual(rec["unresolved_field_count"],sum(map(len,expected.values())))
                self.assertEqual(rec["supplied_record_guardrail_unknown_counts"],
                                 {x["metric"]:x["unknown_count"] for x in b["guardrail_comparisons"]})
                self.assertEqual(rec["design_fingerprint"],d["design_fingerprint"])
                self.assertEqual(rec["records_fingerprint"],b["records_fingerprint"])
                self.assertEqual(rec["observed_through"],END)
                self.assertFalse(rec["actual_receipts_authenticated"])
                self.assertFalse(rec["execution_authorized"])
                byid={x["unit_id"]:x for x in rows}
                assign={x["unit_id"]:x for x in d["assignments"]}
                for t in rec["tasks"]:
                    s=t["scope"];uid=s["unit_id"]
                    self.assertEqual(s["record_fingerprint"],_fingerprint(byid[uid]))
                    self.assertEqual(s["assignment_fingerprint"],_fingerprint(assign[uid]))
                    self.assertEqual(s["row_receipt_ids"],byid[uid]["receipt_ids"])
                    self.assertEqual(s["arm"],assign[uid]["arm"])
                    self.assertEqual(s["match_id"],assign[uid]["match_id"])
                    self.assertFalse(s["row_receipts_prove_fields"])
                    self.assertEqual(t["task_id"],_fingerprint({"design_fingerprint":d["design_fingerprint"],"scope":s}))
                    for f in s["unresolved_fields"]:
                        self.assertEqual(f["declared_value"],byid[uid][f["field"]])
                        self.assertEqual(f["affects_compliance_gate"],f["field"]=="compliance")
                        if f["field"]=="customer_outcome":
                            self.assertEqual(f["affected_guardrails"],["customer_met","customer_not_met"])
                        if f["field"]=="fulfillment_status":
                            self.assertEqual(f["affected_guardrails"],["accepted_delivery"])
                self.assertEqual(rec["recovery_fingerprint"],_fingerprint({k:v for k,v in rec.items() if k!="recovery_fingerprint"}))
                self.assertFalse(r["conditional_practical_effect_met"])

    def test_cli_default_exact_input_isolation_and_fail_closed(self):
        _,p,e,d,rows,_=next(cases())
        args=dict(operation="compare_cohort",packet=p,experiment=e,design=d,records=rows,observed_through=END)
        old=dispatch(args)
        self.assertEqual(old,dispatch(dict(args,include_unresolved_outcome_recovery=False)))
        enabled=dispatch(dict(args,include_unresolved_outcome_recovery=True,include_paired_diagnostics=True))
        self.assertIn("paired_diagnostics",enabled)
        r=enabled["unresolved_outcome_recovery"]
        copied=copy.deepcopy(r)
        rows[1]["receipt_ids"].append("later")
        self.assertEqual(r,copied)
        for bad in (None,1,"true"):
            with self.assertRaises(ValueError):dispatch(dict(args,include_unresolved_outcome_recovery=bad))
        for bad in (rows[:-1],[dict(rows[0],arm="variant"),*rows[1:]],
                    [dict(rows[0],receipt_ids=rows[1]["receipt_ids"]),*rows[1:]]):
            with self.assertRaises(ValueError):dispatch(dict(args,records=bad,include_unresolved_outcome_recovery=True))
        with self.assertRaises(ValueError):dispatch(dict(args,observed_through="2027-01-01T00:00:00Z",include_unresolved_outcome_recovery=True))

    def test_unchanged_exact_task_identity_on_unrelated_row_update(self):
        _,p,e,d,rows,_=next(cases())
        first=compare(p,e,d,rows,observed_through=END,include_unresolved_outcome_recovery=True)["unresolved_outcome_recovery"]
        rows[0]["human_minutes"]+=1
        later=compare(p,e,d,rows,observed_through=END,include_unresolved_outcome_recovery=True)["unresolved_outcome_recovery"]
        self.assertNotEqual(first["records_fingerprint"],later["records_fingerprint"])
        self.assertNotEqual(first["recovery_fingerprint"],later["recovery_fingerprint"])
        self.assertEqual(first["tasks"],later["tasks"])
        rows[1]["receipt_ids"].append("new-receipt")
        changed=compare(p,e,d,rows,observed_through=END,include_unresolved_outcome_recovery=True)["unresolved_outcome_recovery"]
        self.assertNotEqual(changed["tasks"][0]["task_id"],later["tasks"][0]["task_id"])
        self.assertEqual(changed["tasks"][1],later["tasks"][1])

    def test_g3_partial_and_money_hold_keep_precise_unresolved_work(self):
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture();rows=[dict(x,customer_payments=x["settled_receipts"]) for x in rows]
        rows[0].update(compliance="UNKNOWN",complaints=None)
        selected=[rows[0],rows[2]]
        args=(p,e,d,g3,[],[],selected)
        b=review_g3_cohort_records(*args)
        r=review_g3_cohort_records(*args,include_unresolved_outcome_recovery=True)
        self.assertEqual(r["review_route"],b["review_route"])
        self.assertIsNone(r["conditional_comparison"])
        rec=r["unresolved_outcome_recovery"]
        self.assertEqual(task_fields(rec),{"c1":["compliance","complaints"],"v1":["compliance","complaints"]})
        self.assertEqual(rec["missing_record_unit_ids"],["c2","v2"])
        self.assertEqual(rec["eligible_count"],4)
        self.assertEqual(rec["supplied_record_count"],2)
        args=(p,e,d,g3,[],[],[],[],selected)
        part=[dict(unit_id="c2",arm="control",assertions=[dict(field="complaints",value=None,receipt_ids=["partial-c2"],as_of=END)])]
        kw=dict(partial_outcome_records=part,include_unresolved_outcome_recovery=True)
        joined=review_g3_cohort_evidence(*args,**kw)
        self.assertIsNone(joined["conditional_comparison"])
        self.assertEqual(joined["record_review"]["unresolved_outcome_recovery"],rec)
        tasks={t["scope"]["unit_id"]:t for t in joined["review_tasks"] if t["action"]=="INDEPENDENT_ALL_REQUIREMENTS_REVIEW"}
        links={t["scope"]["unit_id"]:t["task_id"] for t in rec["tasks"]}
        self.assertEqual({uid:t["scope"]["unresolved_outcome_recovery_task_id"] for uid,t in tasks.items()
                          if "unresolved_outcome_recovery_task_id" in t["scope"]},links)
        self.assertTrue(any(t["action"]=="REVIEW_G3_PARTIAL_OUTCOME_CONTEXT" and "c2" in t["consumer_unit_ids"] for t in joined["review_tasks"]))
        self.assertEqual({t["scope"]["unit_id"] for t in joined["review_tasks"] if t["action"]=="COMPLETE_ELIGIBLE_UNIT_RECORD"},
                         {"c2","v2"})
        env=dict(operation="review_g3_cohort_evidence",packet=p,experiment=e,design=d,g3_scope=g3,money_exports=[],
                 allocations=[],journey_exports=[],event_exports=[],records=selected,**kw)
        self.assertEqual(dispatch(env),joined)
        for bad in (None,1,"yes"):
            with self.assertRaises(ValueError):review_g3_cohort_evidence(*args,include_unresolved_outcome_recovery=bad)

    def test_g3_complete_money_contradiction_does_not_hide_category_recovery(self):
        from test_execution_workbench_g3 import money_export,money_row,alloc
        from execution_workbench_g3 import prepare_g3_cohort_review
        p,e,o,d,g3=setup()
        _,_,_,rows=fixture();rows=[dict(x,customer_payments=x["settled_receipts"]) for x in rows]
        rows[0].update(paid_costs="1",compliance="UNKNOWN",complaints=None)
        plan=prepare_g3_cohort_review(p,e,d,g3)
        q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-one")
        ex=money_export(q,[money_row("c","COST",200)]);allocations=[alloc("c","c1",200)]
        args=(p,e,d,g3,[ex],allocations,rows)
        before=review_g3_cohort_records(*args)
        enabled=review_g3_cohort_records(*args,include_unresolved_outcome_recovery=True)
        self.assertEqual(before["review_route"],"RECONCILE_SOURCE_CONTEXT_MISMATCH")
        self.assertEqual(enabled["review_route"],before["review_route"])
        self.assertIsNone(enabled["conditional_comparison"])
        self.assertEqual(task_fields(enabled["unresolved_outcome_recovery"]),
                         {"c1":["compliance","complaints"],"v1":["compliance","complaints"]})
        self.assertEqual(enabled["unresolved_outcome_recovery"]["missing_record_unit_ids"],[])
        self.assertEqual(review_g3_cohort_records(*args,include_unresolved_outcome_recovery=False),before)
        env=dict(operation="review_g3_cohort_records",packet=p,experiment=e,design=d,g3_scope=g3,
                 exports=[ex],allocations=allocations,records=rows,include_unresolved_outcome_recovery=True)
        self.assertEqual(dispatch(env),enabled)

    def test_g3_joined_review_task_ids_stay_stable_when_unrelated_record_changes(self):
        p,e,o,d,g3=setup()
        _,_,_,records=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in records]
        records[0].update(compliance="UNKNOWN",complaints=None)
        args=(p,e,d,g3,[],[],[],[],records)
        first=review_g3_cohort_evidence(*args,include_unresolved_outcome_recovery=True)
        records[1]["human_minutes"]+=1
        later=review_g3_cohort_evidence(*args,include_unresolved_outcome_recovery=True)
        def review_links(r):
            return {t["scope"]["unit_id"]:t for t in r["review_tasks"]
                if t["action"]=="INDEPENDENT_ALL_REQUIREMENTS_REVIEW"}
        a,b=first["record_review"]["unresolved_outcome_recovery"],later["record_review"]["unresolved_outcome_recovery"]
        self.assertNotEqual(a["recovery_fingerprint"],b["recovery_fingerprint"])
        self.assertEqual(a["tasks"],b["tasks"])
        self.assertEqual(review_links(first),review_links(later))

if __name__=="__main__":unittest.main()
