"""Owner-local batch projection tests; no private inputs or native source access."""
import unittest
from hashlib import sha256
from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,G3_REVISION,
    prepare_g3_cohort_review,review_g3_journey_exports,review_g3_cohort_evidence,
)
from test_execution_workbench_g3 import setup,money_export
from test_execution_workbench_cohort import fixture

REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)
CAPTURE="2027-01-02T12:00:00Z"
AT="2026-12-26T12:00:01Z"


def context(rev):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    return p,e,d,scope,prepare_g3_cohort_review(p,e,d,scope)


def pick(plan,function,opp=None):
    return next(q for q in plan["source_requests"] if q["function"]==function and
                (opp is None or opp in q["args"] or q["args"][0].get("opportunityId")==opp
                 if isinstance(q["args"][0],dict) else opp is None or opp in q["args"]))


def action(rid="contact-c1",opp="opp-one"):
    return dict(id=rid,projectId="fixture-project",opportunityId=opp,authorityId="authority",action="CONTACT_BUYER",
        performedBy="PERSON",requestKey="private-action-key",createdAt=AT,reference="private ref",
        detail="private detail",confirmedBy="private person")


def commitment(rid,opp,currency="USD"):
    return dict(id=rid,projectId="fixture-project",opportunityId=opp,amountCents=100,currency=currency,
        state="HELD",spentCents=None,settledAt=None,releasedAt=None,createdAt=AT,updatedAt=AT,
        idempotencyKey="private-"+rid,purpose="private purpose",authorizedBy="private actor")


def manual(q,r):
    out={k:r[k] for k in q["minimum_projection_fields"] if k in r}
    for raw,key in q["owner_side_sha256_fields"].items():
        out[key]=None if r[raw] is None else sha256(r[raw].encode()).hexdigest()
    return out


class OwnerJourneyProjectionTests(unittest.TestCase):
    def test_native_action_minimum_projection_exact(self):
        from execution_workbench_g3_owner_exports import project_owner_journey_export
        for rev in REVISIONS:
            p,e,d,s,plan=context(rev);q=pick(plan,"actionsFor","opp-one")
            raw=action()
            out=project_owner_journey_export(p,e,d,s,q["request_id"],[raw],CAPTURE,claimed_complete_history=True)
            expected=money_export(q,[manual(q,raw)])
            self.assertEqual(out["export"],expected)
            self.assertEqual(out["distinct_rows_projected"],1)
            self.assertNotIn("private detail",repr(out))
            self.assertFalse(out["actual_receipts_authenticated"])
            r=review_g3_journey_exports(p,e,d,s,[out["export"]],[])
            self.assertEqual(r["row_reviews"][0]["explicit_contact_unit_ids"],["c1"])
            for bad in (dict(raw,projectId="another"),dict(raw,opportunityId="opp-two")):
                with self.assertRaises(ValueError):
                    project_owner_journey_export(p,e,d,s,q["request_id"],[bad],CAPTURE)
            with self.assertRaises(ValueError):
                project_owner_journey_export(p,e,d,s,q["request_id"],[raw,raw],CAPTURE)

    def test_project_commitments_reuse_exact_projection_and_keep_unknown_scope(self):
        from execution_workbench_g3_owner_exports import project_owner_journey_export
        for rev in REVISIONS:
            p,e,d,s,plan=context(rev);q=pick(plan,"listCommitments")
            raw=[commitment("mapped","opp-one"),commitment("unattributed",None),
                 commitment("other","opp-x"),commitment("foreign-currency","opp-one","EUR")]
            out=project_owner_journey_export(p,e,d,s,q["request_id"],raw,CAPTURE,claimed_complete_history=True,
                 project_commitment_ids=["other","mapped","unattributed"])
            self.assertEqual(out["export"],money_export(q,[manual(q,raw[0])]))
            project=out["project_commitment_export"]
            self.assertFalse(project["claimed_complete_history"])
            self.assertEqual([x["id"] for x in project["rows"]],["mapped","unattributed","other"])
            self.assertEqual(project["rows"][0],out["export"]["rows"][0])
            self.assertIsNot(project["rows"][0],out["export"]["rows"][0])
            out["export"]["rows"][0]["amountCents"]=999
            self.assertEqual(project["rows"][0]["amountCents"],100)
            out["export"]["rows"][0]["amountCents"]=100
            self.assertEqual(out["distinct_rows_projected"],3)
            self.assertEqual(out["scope_excluded_rows"],3)
            self.assertEqual(out["other_currency_rows"],1)
            _,_,_,rows=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
            report=review_g3_cohort_evidence(p,e,d,s,[],[],[out["export"]],[],records,project_commitment_export=project)
            self.assertEqual(report["project_commitment_review"]["duplicate_scoped_commitment_ids"],["mapped"])
            self.assertFalse(report["actual_receipts_authenticated"])
            for bad in (dict(raw[0],currency=None),dict(raw[0],currency="usd"),
                        {k:v for k,v in raw[0].items() if k!="currency"},
                        {k:v for k,v in raw[0].items() if k!="opportunityId"}):
                with self.assertRaises(ValueError):
                    project_owner_journey_export(p,e,d,s,q["request_id"],[bad],CAPTURE,claimed_complete_history=True)
            for ids in (["unknown"],["foreign-currency"],["mapped","mapped"]):
                with self.assertRaises(ValueError):
                    project_owner_journey_export(p,e,d,s,q["request_id"],raw,CAPTURE,project_commitment_ids=ids)

    def test_dependent_event_requires_parent_scope_and_exact_capture(self):
        from execution_workbench_g3_owner_exports import project_owner_journey_export
        for rev in REVISIONS:
            p,e,d,s,plan=context(rev);q=pick(plan,"fulfillmentsForOpportunity","opp-one")
            parent=dict(id="fulfillment-a",projectId="fixture-project",opportunityId="opp-one",agreementId="agreement-a",
                kind="SUPPLIER",createdAt=AT,updatedAt=AT,performer="private worker",supplierName="private supplier")
            parent_export=project_owner_journey_export(p,e,d,s,q["request_id"],[parent],CAPTURE)["export"]
            review=review_g3_journey_exports(p,e,d,s,[parent_export],[])
            eq=review["dependent_event_requests"][0]
            raw=dict(id="event-a",projectId="fixture-project",opportunityId="opp-one",fulfillmentId="fulfillment-a",
                kind="DELIVERED",amountCents=None,refundKey=None,recordedBy="private actor",requestKey="private event",
                createdAt=AT,detail="private delivery",evidenceRef="private evidence")
            out=project_owner_journey_export(p,e,d,s,eq["request_id"],[raw],CAPTURE,prior_journey_exports=[parent_export])
            self.assertEqual(out["export"],money_export(eq,[manual(eq,raw)],complete=False))
            actual=review_g3_journey_exports(p,e,d,s,[parent_export],[out["export"]])
            self.assertEqual(actual["event_reviews"][0]["row_id"],"event-a")
            with self.assertRaises(ValueError):
                project_owner_journey_export(p,e,d,s,eq["request_id"],[raw],CAPTURE)
            for bad in (dict(raw,fulfillmentId="wrong"),dict(raw,opportunityId="opp-two")):
                with self.assertRaises(ValueError):
                    project_owner_journey_export(p,e,d,s,eq["request_id"],[bad],CAPTURE,prior_journey_exports=[parent_export])
            with self.assertRaises(ValueError):
                project_owner_journey_export(p,e,d,s,eq["request_id"],[raw],CAPTURE,prior_journey_exports=[dict(parent_export,claimed_complete_history=True)])

    def test_legacy_no_new_owner_projection(self):
        from execution_workbench_g3_owner_exports import project_owner_journey_export
        p,e,d,s,plan=context(G3_REVISION);q=pick(plan,"actionsFor","opp-one")
        with self.assertRaises(ValueError):project_owner_journey_export(p,e,d,s,q["request_id"],[action()],CAPTURE)


    def test_batch_exact_single_parity_and_source_fail_closed(self):
        from execution_workbench_g3_owner_exports import project_owner_journey_export,project_owner_journey_exports
        for rev in REVISIONS:
            p,e,d,s,plan=context(rev)
            aq=pick(plan,"actionsFor","opp-one");cq=pick(plan,"listCommitments")
            fq=pick(plan,"fulfillmentsForOpportunity","opp-one")
            parent=dict(id="fulfillment-a",projectId="fixture-project",opportunityId="opp-one",agreementId="agreement-a",
                kind="SUPPLIER",createdAt=AT,updatedAt=AT,performer="private worker",supplierName="private supplier")
            raw=dict(id="event-a",projectId="fixture-project",opportunityId="opp-one",fulfillmentId="fulfillment-a",
                kind="DELIVERED",amountCents=None,refundKey=None,recordedBy="private actor",requestKey="private event",
                createdAt=AT,detail="private delivery",evidenceRef="private evidence")
            def capture(q,rows,**extra):
                return dict(request_id=q["request_id"],native_rows=rows,captured_at=CAPTURE,claimed_complete_history=True,**extra)
            captures=[capture(aq,[action()]),capture(cq,[commitment("mapped","opp-one"),commitment("other",None)],
                         project_commitment_ids=["mapped","other"]),capture(fq,[parent])]
            event=dict(fulfillment_id="fulfillment-a",native_rows=[raw],captured_at=CAPTURE,claimed_complete_history=True)
            singles=[project_owner_journey_export(p,e,d,s,x["request_id"],x["native_rows"],x["captured_at"],
                claimed_complete_history=True,**({"project_commitment_ids":x["project_commitment_ids"]} if "project_commitment_ids" in x else {})) for x in captures]
            base=[x["export"] for x in singles]
            eq=review_g3_journey_exports(p,e,d,s,base,[])["dependent_event_requests"][0]
            se=project_owner_journey_export(p,e,d,s,eq["request_id"],[raw],CAPTURE,claimed_complete_history=True,prior_journey_exports=base)
            out=project_owner_journey_exports(p,e,d,s,captures,dependent_captures=[event])
            self.assertEqual(out["base_exports"],base)
            self.assertEqual(out["event_exports"],[se["export"]])
            self.assertEqual(out["project_commitment_export"],singles[1]["project_commitment_export"])
            self.assertIsNot(out["base_exports"][1]["rows"][0],out["project_commitment_export"]["rows"][0])
            out["base_exports"][1]["rows"][0]["amountCents"]=999
            self.assertEqual(out["project_commitment_export"]["rows"][0]["amountCents"],100)
            out["base_exports"][1]["rows"][0]["amountCents"]=100
            self.assertEqual([x["projection_fingerprint"] for x in out["capture_receipts"]],
                [x["projection_fingerprint"] for x in singles+[se]])
            self.assertEqual(out["native_rows_supplied"],5)
            self.assertNotIn("private ",repr(out))
            self.assertFalse(out["actual_receipts_authenticated"])
            self.assertFalse(out["execution_authorized"])
            for base_bad,events_bad in [
                (captures+[captures[0]],[]),(captures,[event,event]),(captures,[dict(event,fulfillment_id="wrong")]),
                (captures[:-1],[event]),(captures,[dict(event,native_rows=[dict(raw,opportunityId="opp-two")])]),
                (captures+[dict(captures[0],request_id="unknown")],[]),
                ([dict(captures[0],native_rows=[action()]*20001)],[]),
                ([dict(captures[0],native_rows=[action(rid=str(i)) for i in range(10001)]),
                  dict(captures[2],native_rows=[dict(parent,id=str(i)) for i in range(10000)])],[])]:
                with self.assertRaises(ValueError):
                    project_owner_journey_exports(p,e,d,s,base_bad,dependent_captures=events_bad)
            oq=pick(plan,"actionsFor","opp-two")
            with self.assertRaises(ValueError):
                project_owner_journey_exports(p,e,d,s,[captures[0],capture(oq,[action(opp="opp-two")])])
