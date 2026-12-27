"""Synthetic exact-scope refund reconciliation; no authenticated outcome."""
import unittest
from execution_workbench_g3 import prepare_g3_cohort_review, review_g3_journey_exports
from test_execution_workbench_g3_revision import export
from test_execution_workbench_g3_receipt_window import case, FIXTURES, INSIDE, CLOSE, result
from test_execution_workbench_g3_refund_tasks import BEFORE, LATE, KEY, OTHER

AUTH=("REFUND_AUTHORIZED",KEY,700,BEFORE)
UNKNOWN=("REFUND_UNKNOWN",KEY,None,BEFORE)
LATE_CONFIRM=("REFUND_CONFIRMED",KEY,700,LATE)

def with_history(scope, history, *, declared="0", shared=False, second_declared="0",
                 partial=False, paid_refund="0", omit_unit=False, parent_created="2026-12-23T00:00:00Z"):
    args=list(case(scope,payment=INSIDE,settlement=INSIDE,availability=INSIDE))
    p,e,c,g=args[:4]
    if shared:
        g=dict(g,bindings=g["bindings"]+[dict(unit_id="fixture_b",opportunity_id="fixture_opp",
            binding_receipt_id="fixture_binding_b",contact_action_ids=[])])
        args[3]=g
    records=args[-1]
    records[0]["outstanding_refund_obligations"]=declared
    records[0]["paid_refunds"]=paid_refund
    if second_declared!="0":
        b=records[1]
        b.update(sale_status="PAID",fulfillment_status="DELIVERED_ACCEPTED",customer_outcome="MET",
                 customer_payments="10",settled_receipts="0",outstanding_refund_obligations=second_declared)
    if omit_unit:args[-1]=records[:1]
    plan=prepare_g3_cohort_review(p,e,c,g)
    q=next(q for q in plan["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
    fid="fixture_ful"
    args[6]=[export(q,[dict(id=fid,projectId="fixture_project",opportunityId="fixture_opp",
        agreementId="fixture_agreement",kind="SUPPLIER",createdAt=parent_created,updatedAt=max(BEFORE,parent_created))])]
    q=review_g3_journey_exports(p,e,c,g,args[6],[])["dependent_event_requests"][0]
    rows=[dict(id=f"{fid}_evt_{i}",projectId="fixture_project",opportunityId="fixture_opp",
        fulfillmentId=fid,kind=kind,amountCents=amount,refundKeySha256=key,
        recordedBySha256="c"*64,requestKeySha256=f"{i+1:064x}",createdAt=at)
        for i,(kind,key,amount,at) in enumerate(history)]
    ev=export(q,rows)
    if partial:
        from execution_intelligence import _fingerprint
        ev["claimed_complete_history"]=False
        ev["export_fingerprint"]=_fingerprint({k:v for k,v in ev.items() if k!="export_fingerprint"})
    args[7]=[ev]
    return args

def aggregate_conflicts(r):
    return [t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_AGGREGATE_REFUND_SCOPE"]

def conflicts(r):
    return [t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_REFUND_SCOPE"]

class RefundScope(unittest.TestCase):
    def test_four_mechanisms_positive_unknown_late_confirm_blocks_false_comparison(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=with_history(scope,[AUTH,UNKNOWN,LATE_CONFIRM]);r=result(args)
                self.assertIsNone(r["conditional_comparison"])
                self.assertIsNotNone(r["record_review"]["conditional_comparison"])
                self.assertEqual(r["review_route"],"RECONCILE_CROSS_SOURCE_CONTRADICTIONS")
                self.assertEqual(len(conflicts(r)),1)
                t=conflicts(r)[0];s=t["scope"]
                self.assertEqual(t["consumer_unit_ids"],["fixture_a"])
                self.assertEqual(s["authorization_amount_cents"],700)
                self.assertEqual(s["declared_paid_plus_outstanding_cents"],0)
                self.assertEqual(s["refund_key_sha256"],KEY)
                self.assertEqual([x["timing"] for x in s["events"]],
                                 ["AT_OR_BEFORE_CUTOFF","AT_OR_BEFORE_CUTOFF","AFTER_CUTOFF"])
                self.assertEqual(len(r["journey_review"]["event_reviews"]),3)
                self.assertEqual(len(r["record_review"]["unit_reviews"]),2)
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["execution_authorized"])
    def test_aggregate_scope_not_per_unit_or_arm(self):
        for dec,second,hold in (("3","4",False),("3","3",True),("0","6",True)):
            with self.subTest(dec=dec,second=second):
                r=result(with_history(FIXTURES[0],[AUTH,UNKNOWN,LATE_CONFIRM],
                                      declared=dec,shared=True,second_declared=second))
                self.assertEqual(bool(conflicts(r)),hold)
                self.assertEqual(r["conditional_comparison"] is None,hold)
                if hold:self.assertEqual(conflicts(r)[0]["consumer_unit_ids"],["fixture_a","fixture_b"])
        # Unrelated unit's declaration cannot cover this bounded refund scope.
        r=result(with_history(FIXTURES[0],[AUTH,UNKNOWN],second_declared="7"))
        self.assertIsNone(r["conditional_comparison"])
        self.assertEqual(conflicts(r)[0]["consumer_unit_ids"],["fixture_a"])
    def test_distinct_unresolved_keys_do_not_reuse_same_declaration(self):
        second=("REFUND_AUTHORIZED",OTHER,700,BEFORE)
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                history=[AUTH,UNKNOWN,second,("REFUND_UNKNOWN",OTHER,None,BEFORE),LATE_CONFIRM]
                r=result(with_history(scope,history,declared="7"))
                self.assertIsNone(r["conditional_comparison"])
                self.assertIsNotNone(r["record_review"]["conditional_comparison"])
                self.assertEqual(len(aggregate_conflicts(r)),1)
                t=aggregate_conflicts(r)[0];s=t["scope"]
                self.assertEqual(t["consumer_unit_ids"],["fixture_a"])
                self.assertEqual(s["aggregate_authorization_cents"],1400)
                self.assertEqual(s["declared_paid_plus_outstanding_cents"],700)
                self.assertEqual({x["refund_key_sha256"] for x in s["authorizations"]},{KEY,OTHER})
                self.assertEqual({x["refund_history_review_task_id"] for x in s["authorizations"]},
                    {t["task_id"] for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"})
                self.assertEqual(len(r["journey_review"]["event_reviews"]),5)
                self.assertEqual(len(r["record_review"]["unit_reviews"]),2)
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["execution_authorized"])

    def test_distinct_key_exact_aggregate_and_terminal_controls(self):
        second=("REFUND_AUTHORIZED",OTHER,700,BEFORE)
        for history,declared,paid,hold in (
            ([AUTH,second],"14","0",False),
            ([AUTH,second],"8","6",False),
            ([AUTH,second],"13","0",True),
            ([AUTH,second],"0","0",True),
            ([AUTH,second,("REFUND_CONFIRMED",OTHER,700,CLOSE)],"7","0",False),
            ([AUTH,second,("REFUND_FAILED",OTHER,None,BEFORE)],"7","0",False),
            ([AUTH,second,second],"7","0",False),
            ([AUTH,("REFUND_AUTHORIZED",OTHER,700,LATE)],"7","0",False),
            ([AUTH,("REFUND_AUTHORIZED",None,700,BEFORE)],"7","0",False)):
            with self.subTest(history=history,declared=declared):
                r=result(with_history(FIXTURES[0],history,declared=declared,paid_refund=paid))
                self.assertEqual(bool(aggregate_conflicts(r)),hold)
                self.assertEqual(r["conditional_comparison"] is None,hold)
                self.assertEqual(len(r["journey_review"]["event_reviews"]),len(history))
        for total,hold in (("7",False),("6",True)):
            r=result(with_history(FIXTURES[1],[AUTH,second],declared="7",shared=True,second_declared=total))
            self.assertEqual(bool(aggregate_conflicts(r)),hold)
            if hold:self.assertEqual(aggregate_conflicts(r)[0]["consumer_unit_ids"],["fixture_a","fixture_b"])
        r=result(with_history(FIXTURES[1],[AUTH,second],declared="7",partial=True))
        self.assertFalse(aggregate_conflicts(r))

    def test_distinct_fulfillment_keys_share_exact_opportunity_declaration(self):
        for scope in FIXTURES:
            for key in (KEY,OTHER):
                for declared,distinct_agreement,hold in (("7",True,True),("14",True,False),("7",False,False)):
                    with self.subTest(scope=scope,key=key,declared=declared,distinct_agreement=distinct_agreement):
                        args=with_history(scope,[AUTH],declared=declared)
                        p,e,c,g=args[:4]
                        q=next(q for q in prepare_g3_cohort_review(p,e,c,g)["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
                        rows=args[6][0]["rows"]
                        other=dict(rows[0],id="fixture_ful_other",agreementId="fixture_agreement_other" if distinct_agreement else rows[0]["agreementId"])
                        args[6]=[export(q,[*rows,other])]
                        dep=review_g3_journey_exports(p,e,c,g,args[6],[])["dependent_event_requests"]
                        q2=next(q for q in dep if q["args"][0]=="fixture_ful_other")
                        q1=next(q for q in dep if q["args"][0]=="fixture_ful")
                        row2=dict(args[7][0]["rows"][0],id="fixture_other_evt",fulfillmentId="fixture_ful_other",requestKeySha256="f"*64,refundKeySha256=key)
                        args[7]=[export(q1,args[7][0]["rows"]),export(q2,[row2])]
                        r=result(args)
                        ts=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_MULTI_FULFILLMENT_REFUND_SCOPE"]
                        self.assertEqual(bool(ts),hold)
                        self.assertEqual(r["conditional_comparison"] is None,hold)
                        self.assertFalse(aggregate_conflicts(r))
                        self.assertEqual(len([t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"]),2)
                        self.assertEqual(len(r["journey_review"]["event_reviews"]),2)
                        if hold:
                            self.assertEqual(ts[0]["scope"]["aggregate_authorization_cents"],1400)
                            self.assertEqual(len(ts[0]["scope"]["fulfillments"]),2)
                            self.assertEqual(ts[0]["consumer_unit_ids"],["fixture_a"])

    def test_duplicate_fulfillment_agreements_route_owner_and_isolate_disputed_context(self):
        action="RECONCILE_G3_FULFILLMENT_AGREEMENT_IDENTITY"
        for scope in FIXTURES:
            for mode in ("no_events","disputed_only","independent_aggregate","unique_control"):
                with self.subTest(scope=scope,mode=mode):
                    args=with_history(scope,[AUTH],declared="7" if mode=="independent_aggregate" else "0")
                    p,e,c,g=args[:4]
                    q=next(q for q in prepare_g3_cohort_review(p,e,c,g)["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
                    first=args[6][0]["rows"][0]
                    parents=[first,dict(first,id="fixture_ful_other",
                        agreementId="fixture_agreement_other" if mode=="unique_control" else first["agreementId"])]
                    if mode=="independent_aggregate":
                        parents.extend(dict(first,id=f"fixture_ful_{i}",agreementId=f"fixture_agreement_{i}") for i in (2,3))
                    args[6]=[export(q,parents)]
                    dep=review_g3_journey_exports(p,e,c,g,args[6],[])["dependent_event_requests"]
                    original=args[7][0]["rows"][0]
                    args[7]=[] if mode=="no_events" else [
                        export(q2,[dict(original,id=q2["args"][0]+"_evt",fulfillmentId=q2["args"][0])]) for q2 in dep]
                    r=result(args)
                    tasks=[t for t in r["review_tasks"] if t["action"]==action]
                    self.assertEqual(len(tasks),int(mode!="unique_control"))
                    if tasks:
                        t=tasks[0];self.assertEqual(t["consumer_unit_ids"],["fixture_a"])
                        self.assertEqual(t["scope"]["agreement_id"],first["agreementId"])
                        rows=t["scope"]["rows"]
                        self.assertEqual({x["row_id"] for x in rows},{first["id"],parents[1]["id"]})
                        refs={x["row_id"]:x for x in r["journey_review"]["row_reviews"]}
                        for row in rows:
                            self.assertEqual({k:row[k] for k in ("row_fingerprint","request_id","export_fingerprint","source_status","projection")},
                                             {k:refs[row["row_id"]][k] for k in ("row_fingerprint","request_id","export_fingerprint","source_status","projection")})
                        self.assertFalse(t["scope"]["customer_outcome_proven"])
                    histories=[t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"]
                    self.assertEqual(len(histories),len(args[7]))
                    self.assertEqual(len(r["journey_review"]["row_reviews"]),len(parents))
                    for history in histories:
                        disputed=history["scope"]["fulfillment_id"] in {first["id"],parents[1]["id"]} and mode!="unique_control"
                        self.assertEqual("DUPLICATE_FULFILLMENT_AGREEMENT_ID" in history["scope"]["history_flags"],disputed)
                        if disputed:self.assertEqual(history["scope"]["agreement_identity_review_task_id"],tasks[0]["task_id"])
                    multi=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_MULTI_FULFILLMENT_REFUND_SCOPE"]
                    if mode=="independent_aggregate":
                        self.assertEqual(len(multi),1)
                        self.assertEqual({x["fulfillment_id"] for x in multi[0]["scope"]["fulfillments"]},{"fixture_ful_2","fixture_ful_3"})
                        self.assertEqual(multi[0]["scope"]["aggregate_authorization_cents"],1400)
                    else:self.assertFalse(multi)
                    self.assertEqual(len(conflicts(r)),2 if mode=="unique_control" else 0)
                    self.assertEqual(r["conditional_comparison"] is None,mode in ("unique_control","independent_aggregate"))
                    self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])

    def test_duplicate_native_request_identity_is_not_two_refund_authorizations(self):
        second=("REFUND_AUTHORIZED",OTHER,700,BEFORE)
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=with_history(scope,[AUTH,second],declared="7")
                rows=args[7][0]["rows"]
                rows[1]["requestKeySha256"]=rows[0]["requestKeySha256"]
                from execution_intelligence import _fingerprint
                args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
                r=result(args)
                self.assertFalse(aggregate_conflicts(r))
                self.assertFalse(conflicts(r))
                self.assertIsNotNone(r["conditional_comparison"])
                reviews=[t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"]
                self.assertEqual(len(reviews),2)
                self.assertEqual(len(r["journey_review"]["event_reviews"]),2)
                for t in reviews:
                    self.assertIn("DUPLICATE_FULFILLMENT_REQUEST_KEY",t["scope"]["history_flags"])
                    ref=t["scope"]["request_identity_conflicts"][0]
                    self.assertEqual(ref["row_count"],2)
                    group=next(g for g in r["refund_request_identity_review_groups"] if g["group_id"]==ref["group_id"])
                    self.assertEqual({x["row_id"] for x in group["rows"]},{x["id"] for x in rows})
                self.assertFalse(r["actual_receipts_authenticated"])
                self.assertFalse(r["execution_authorized"])

    def test_same_request_hash_on_distinct_fulfillments_is_not_duplicate(self):
        for scope in FIXTURES:
            for key in (KEY,OTHER):
                with self.subTest(scope=scope,key=key):
                    args=with_history(scope,[AUTH],declared="7")
                    p,e,c,g=args[:4]
                    q=next(q for q in prepare_g3_cohort_review(p,e,c,g)["source_requests"] if q["function"]=="fulfillmentsForOpportunity")
                    first=args[6][0]["rows"][0]
                    other=dict(first,id="fixture_ful_other",agreementId="fixture_agreement_other")
                    args[6]=[export(q,[first,other])]
                    dep=review_g3_journey_exports(p,e,c,g,args[6],[])["dependent_event_requests"]
                    q1=next(q for q in dep if q["args"][0]==first["id"])
                    q2=next(q for q in dep if q["args"][0]==other["id"])
                    row1=args[7][0]["rows"][0]
                    row2=dict(row1,id="fixture_other_evt",fulfillmentId=other["id"],refundKeySha256=key)
                    args[7]=[export(q1,[row1]),export(q2,[row2])]
                    r=result(args)
                    self.assertIsNone(r["conditional_comparison"])
                    tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_DECLARED_MULTI_FULFILLMENT_REFUND_SCOPE"]
                    self.assertEqual(len(tasks),1);self.assertEqual(tasks[0]["scope"]["aggregate_authorization_cents"],1400)
                    for t in r["review_tasks"]:
                        if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY":
                            self.assertNotIn("DUPLICATE_FULFILLMENT_REQUEST_KEY",t["scope"]["history_flags"])

    def test_request_identity_collision_with_nonrefund_or_late_row_excludes_affected_history_only(self):
        for kind,key,amount,at in (("WORK_COMPLETE",None,None,BEFORE),("REFUND_CONFIRMED",OTHER,700,LATE)):
            with self.subTest(kind=kind):
                args=with_history(FIXTURES[0],[AUTH,(kind,key,amount,at)],declared="0")
                rows=args[7][0]["rows"]
                rows[1]["requestKeySha256"]=rows[0]["requestKeySha256"]
                from execution_intelligence import _fingerprint
                args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
                r=result(args)
                self.assertFalse(conflicts(r));self.assertFalse(aggregate_conflicts(r))
                self.assertEqual(len(r["journey_review"]["event_reviews"]),2)
                review=next(t for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY")
                self.assertEqual(review["scope"]["request_identity_conflicts"][0]["row_count"],2)
                self.assertEqual(len(r["refund_request_identity_review_groups"][0]["rows"]),2)
        # An unrelated exact clean authorization is still independently held.
        args=with_history(FIXTURES[1],[AUTH,("WORK_COMPLETE",None,None,BEFORE),
                                      ("REFUND_AUTHORIZED",OTHER,700,BEFORE)],declared="0")
        rows=args[7][0]["rows"];rows[1]["requestKeySha256"]=rows[0]["requestKeySha256"]
        from execution_intelligence import _fingerprint
        args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
        r=result(args);self.assertEqual(len(conflicts(r)),1)
        self.assertEqual(conflicts(r)[0]["scope"]["refund_key_sha256"],OTHER)
        self.assertIsNone(r["conditional_comparison"])

    def test_collision_context_materialized_once_with_linear_references(self):
        from execution_intelligence import _fingerprint
        for n in (20,40,80):
            with self.subTest(n=n):
                args=with_history(FIXTURES[0],[("REFUND_AUTHORIZED",f"{i+1:064x}",700,BEFORE) for i in range(n)],declared="7")
                for row in args[7][0]["rows"]:row["requestKeySha256"]="e"*64
                args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
                r=result(args)
                self.assertEqual(len(r["journey_review"]["event_reviews"]),n)
                self.assertFalse(conflicts(r));self.assertFalse(aggregate_conflicts(r))
                groups=r["refund_request_identity_review_groups"]
                self.assertEqual(len(groups),1);self.assertEqual(len(groups[0]["rows"]),n)
                scopes=[t["scope"] for t in r["review_tasks"] if t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY"]
                self.assertEqual(len(scopes),n)
                for item in scopes:
                    ref=item["request_identity_conflicts"][0]
                    self.assertEqual(ref["group_id"],groups[0]["group_id"])
                    self.assertEqual(ref["row_count"],n);self.assertNotIn("rows",ref)

    def test_nonrefund_identity_collision_routes_exact_owner_without_refund_inference(self):
        from execution_intelligence import _fingerprint
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                args=with_history(scope,[("WORK_COMPLETE",None,None,BEFORE),
                                         ("DELIVERED",None,None,BEFORE),
                                         ("ACCEPTED",None,None,LATE)],declared="0")
                rows=args[7][0]["rows"];rows[1]["requestKeySha256"]=rows[0]["requestKeySha256"]
                args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
                r=result(args)
                ts=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_G3_FULFILLMENT_REQUEST_IDENTITY"]
                self.assertEqual(len(ts),1);self.assertEqual(ts[0]["consumer_unit_ids"],["fixture_a"])
                group=r["fulfillment_request_identity_review_groups"][0]
                self.assertEqual(group["group_id"],ts[0]["scope"]["group_id"])
                self.assertEqual({x["row_id"] for x in group["rows"]},{x["id"] for x in rows[:2]})
                self.assertEqual(len(r["journey_review"]["event_reviews"]),3)
                self.assertNotIn("refund_request_identity_review_groups",r)
                self.assertFalse(conflicts(r));self.assertFalse(aggregate_conflicts(r))
                self.assertFalse(any(t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY" for t in r["review_tasks"]))
                self.assertFalse(r["actual_receipts_authenticated"]);self.assertFalse(r["execution_authorized"])
                self.assertEqual(r["conditional_comparison"],r["record_review"]["conditional_comparison"])
                # Unique request identities aren't routed as collision.
                rows[1]["requestKeySha256"]="f"*64
                args[7][0]["export_fingerprint"]=_fingerprint({k:v for k,v in args[7][0].items() if k!="export_fingerprint"})
                r=result(args)
                self.assertNotIn("fulfillment_request_identity_review_groups",r)
                self.assertFalse(any(t["action"]=="RECONCILE_G3_FULFILLMENT_REQUEST_IDENTITY" for t in r["review_tasks"]))

    def test_exact_boundaries_and_no_double_count(self):
        for history,declared,paid,hold in (
            ([AUTH],"0","0",True),
            ([("REFUND_AUTHORIZED",KEY,700,CLOSE)],"0","0",True),
            ([AUTH,UNKNOWN,LATE_CONFIRM],"5","2",False),
            ([AUTH,UNKNOWN],"8","0",False),
            ([AUTH,("REFUND_CONFIRMED",KEY,700,CLOSE)],"0","0",False),
            ([AUTH,("REFUND_FAILED",KEY,None,BEFORE)],"0","0",False),
            ([("REFUND_AUTHORIZED",KEY,700,LATE)],"0","0",False),
            ([AUTH,AUTH,UNKNOWN],"7","0",False),
            ([("REFUND_AUTHORIZED",None,700,BEFORE)],"0","0",False),
            ([("REFUND_AUTHORIZED",KEY,0,BEFORE),UNKNOWN],"0","0",False)):
            with self.subTest(history=history,declared=declared,paid=paid):
                r=result(with_history(FIXTURES[0],history,declared=declared,paid_refund=paid))
                self.assertEqual(bool(conflicts(r)),hold)
                self.assertTrue(any(t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY" for t in r["review_tasks"]))
                self.assertEqual(len(r["journey_review"]["event_reviews"]),len(history))
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],shared=True,omit_unit=True))
        self.assertFalse(conflicts(r))
        self.assertIsNone(r["conditional_comparison"]) # already incomplete
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],partial=True))
        self.assertFalse(conflicts(r)) # source is partial, no exact full-cutoff contradiction inferred
        self.assertTrue(any(t["action"]=="REVIEW_G3_REFUND_EVENT_HISTORY" for t in r["review_tasks"]))
        r=result(with_history(FIXTURES[1],[AUTH,UNKNOWN],parent_created="2026-12-24T12:30:00Z"))
        self.assertFalse(conflicts(r)) # malformed chronology is retained for owner review
        self.assertEqual(len(r["journey_review"]["event_reviews"]),2)
        r=result(with_history(FIXTURES[1],[AUTH,("REFUND_UNKNOWN",KEY,None,"2026-12-24T01:00:00Z")]))
        self.assertFalse(conflicts(r)) # impossible ordered history is not assigned a liability
        self.assertEqual(len(r["journey_review"]["event_reviews"]),2)

if __name__=="__main__":unittest.main()
