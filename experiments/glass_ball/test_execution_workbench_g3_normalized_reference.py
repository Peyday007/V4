"""Optional owner-side identity projection: original raw hash plus exact trim hash."""
import unittest
from hashlib import sha256
from execution_intelligence import _fingerprint
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,G3_REVISION,G3_DEPLOYED_CONTRACT_REVISIONS,
    prepare_g3_cohort_review,review_g3_money_exports,review_g3_cohort_evidence,
)
from test_execution_workbench_g3 import setup,money_export,alloc
from test_execution_workbench_g3_missing_reference import receipt
from test_execution_workbench_cohort import fixture

MODE="ECMASCRIPT_TRIM_SHA256_NULL_IF_EMPTY_V1"
KEY="verifiedReferenceIdentitySha256"
REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)


def h(value):
    return sha256(value.encode()).hexdigest()


def context(rev,mode=True):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    if mode:scope["reference_identity_projection"]=MODE
    plan=prepare_g3_cohort_review(p,e,d,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and
           q["args"][0]["opportunityId"]=="opp-two")
    _,_,_,rows=fixture()
    return p,e,d,scope,plan,q,[dict(r,customer_payments=r["settled_receipts"]) for r in rows]


def projected(rid,raw,identity,kind="SETTLEMENT",amount=5000):
    r=receipt(rid,kind,None if raw is None else h(raw),amount)
    r[KEY]=None if identity is None else h(identity)
    return r


class NormalizedReferenceTests(unittest.TestCase):
    def test_scoped_normalization_and_exact_recovery(self):
        for rev in REVISIONS:
            p,e,d,scope,plan,q,records=context(rev)
            _,_,_,prior_scope,prior,priorq,_=context(rev,False)
            self.assertNotEqual(q["request_id"],priorq["request_id"])
            self.assertIn(KEY,q["minimum_projection_fields"])
            self.assertNotIn(KEY,priorq["minimum_projection_fields"])
            for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
                for rows,flag,digest in (
                    ([projected("a"," \u00a0\t ",None,kind)],"VERIFIED_REFERENCE_NORMALIZED_EMPTY",h(" \u00a0\t ")),
                    ([projected("a","\tref\t","ref",kind),projected("b","ref","ref",kind)],
                     "DUPLICATE_CUSTOMER_PAYMENT_REFERENCE" if kind=="CUSTOMER_PAYMENT" else
                     "SHARED_SETTLEMENT_REFERENCE_RECONCILIATION_REQUIRED",h("ref"))):
                    with self.subTest(rev=rev,kind=kind,flag=flag):
                        ex=money_export(q,rows)
                        r=review_g3_cohort_evidence(p,e,d,scope,[ex],[alloc("a","v1",5000)],[],[],records)
                        self.assertIsNone(r["conditional_comparison"])
                        tasks=[t for t in r["review_tasks"] if t["action"]=="RECONCILE_MONEY_RECEIPT_IDENTITY"]
                        self.assertEqual(len(tasks),1)
                        self.assertEqual(tasks[0]["scope"]["flag"],flag)
                        self.assertEqual(tasks[0]["scope"]["identity_sha256"],digest)
                        self.assertEqual(set(tasks[0]["scope"]["row_ids"]),{x["id"] for x in rows})
                        for item in tasks[0]["scope"]["rows"]:
                            original=next(x for x in rows if x["id"]==item["row_id"])
                            self.assertEqual(item["raw_reference_sha256"],original["verifiedReferenceSha256"])
                            self.assertEqual(item["reference_identity_sha256"],original[KEY])
            # Missing derived field and old request replay cannot satisfy the new scope.
            row=projected("a","ref","ref")
            with self.assertRaises(ValueError):
                review_g3_money_exports(p,e,d,scope,[money_export(q,[{k:v for k,v in row.items() if k!=KEY}])],[])
            with self.assertRaises(ValueError):
                review_g3_money_exports(p,e,d,scope,[money_export(priorq,[{k:v for k,v in row.items() if k!=KEY}])],[])
            for bad in (projected("a",None,"ref"),projected("a","","ref"),projected("a","ref","")):
                with self.assertRaises(ValueError):
                    review_g3_money_exports(p,e,d,scope,[money_export(q,[bad])],[])

    def test_owner_projection_exact_ecmascript_trim_and_privacy(self):
        from execution_workbench_g3 import project_g3_owner_money_row
        for rev in REVISIONS:
            p,e,d,scope,plan,q,records=context(rev)
            for raw,canonical in ((" \u00a0\ufeff\tref\u2028 ","ref"),("\u0085ref\u0085","\u0085ref\u0085"),
                                  ("\u2000\n",None),(None,None),("",""),("A  B","A  B"),("a","a")):
                native=dict(id="a",projectId="fixture-project",opportunityId="opp-two",commitmentId=None,
                    idempotencyKey="private key",payloadFingerprint=h("payload"),kind="SETTLEMENT",amountCents=5000,
                    currency="USD",verifiedReference=raw,fundsAvailableAt="2026-12-26T12:00:02Z",
                    occurredAt="2026-12-26T12:00:00Z",createdAt="2026-12-26T12:00:01Z",recordedBy="private actor",note="private note")
                out=project_g3_owner_money_row(q,native)
                self.assertEqual(set(out),set(q["minimum_projection_fields"]))
                self.assertEqual(out["verifiedReferenceSha256"],None if raw is None else h(raw))
                self.assertEqual(out[KEY],None if not canonical else h(canonical))
                self.assertNotIn("note",out)
                self.assertNotIn("verifiedReference",out)
                report=review_g3_money_exports(p,e,d,scope,[money_export(q,[out])],[])
                self.assertEqual(report["row_count"],1)
            _,_,_,prior_scope,prior,priorq,_=context(rev,False)
            with self.assertRaises(ValueError):project_g3_owner_money_row(priorq,native)

    def test_bounded_owner_projection_refuses_out_of_scope_before_hash(self):
        from execution_workbench_g3 import project_g3_owner_money_row
        for rev in REVISIONS:
            p,e,d,scope,plan,q,records=context(rev)
            empty=review_g3_cohort_evidence(p,e,d,scope,[],[],[],[],records)
            coverage=next(t["scope"]["owner_coverage"] for t in empty["review_tasks"]
                          if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
            project=coverage["bounded_row_context"]
            native=dict(id="a",projectId="fixture-project",opportunityId=None,commitmentId=None,
                        idempotencyKey="private key",payloadFingerprint=h("payload"),kind="COST",amountCents=100,
                        currency="USD",verifiedReference=" ref ",fundsAvailableAt=None,occurredAt="2026-12-26T12:00:00Z",
                        createdAt="2026-12-26T12:00:01Z",recordedBy="private actor")
            for kind in ("COST","UNPAID_COMMITMENT","COMMITMENT_PAID","COMMITMENT_RELEASED"):
                out=project_g3_owner_money_row(project,dict(native,kind=kind))
                self.assertEqual(out[KEY],h("ref"))
            for kind in ("CUSTOMER_PAYMENT","SETTLEMENT","CAPITAL_IN"):
                with self.assertRaises(ValueError):project_g3_owner_money_row(project,dict(native,kind=kind))
            for request in (dict(project,args=[dict(project["args"][0],currency="EUR")]),
                            dict(project,args=[dict(project["args"][0],limit=1)]),
                            dict(project,args=[dict(project["args"][0],extra=True)]),
                            dict(project,args=[])):
                with self.assertRaises(ValueError):project_g3_owner_money_row(request,native)
            scoped=dict(native,opportunityId="opp-two")
            for request in (dict(q,args=[dict(q["args"][0],projectId="other-project")]),
                            dict(q,args=[dict(q["args"][0],kinds=["COST"])])):
                with self.assertRaises(ValueError):project_g3_owner_money_row(request,scoped)

    def test_inconsistent_owner_normalization_fails_closed_across_scopes(self):
        for rev in REVISIONS:
            p,e,d,scope,plan,q,records=context(rev)
            for rows in (
                [projected("a","ref","ref"),projected("b","ref","other-asserted")],
                [projected("a","  ref  ","ref"),projected("b","ref","other-asserted")],
                [projected("a","ref","other-asserted"),projected("b","other-asserted",None)],
                [projected("a","ref","other-asserted"),projected("b","other-asserted","ref")]):
                ex=money_export(q,rows)
                with self.assertRaisesRegex(ValueError,"conflicting owner reference identity"):
                    review_g3_money_exports(p,e,d,scope,[ex],[alloc("a","v1",5000)])
                with self.assertRaisesRegex(ValueError,"conflicting owner reference identity"):
                    review_g3_cohort_evidence(p,e,d,scope,[ex],[alloc("a","v1",5000)],[],[],records)
            empty=review_g3_cohort_evidence(p,e,d,scope,[],[],[],[],records)
            project=next(t["scope"]["owner_coverage"]["bounded_row_context"] for t in empty["review_tasks"]
                         if t["action"]=="RECONCILE_PROJECT_SHARED_COSTS")
            one=money_export(q,[projected("a","ref","ref")])
            cost=projected("other","ref","other-asserted",kind="COST",amount=100)
            cost["opportunityId"]=None
            with self.assertRaisesRegex(ValueError,"conflicting owner reference identity"):
                review_g3_cohort_evidence(p,e,d,scope,[one],[alloc("a","v1",5000)],[],[],records,
                                          project_row_export=money_export(project,[cost],complete=False))

    def test_legacy_scope_opt_in_refused(self):
        for rev in (G3_REVISION,*G3_DEPLOYED_CONTRACT_REVISIONS):
            with self.assertRaises(ValueError):context(rev)
