"""Native positive receipts without an actual reference cannot cover declarations."""
import unittest
from hashlib import sha256
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,G3_REVISION,G3_DEPLOYED_CONTRACT_REVISIONS,
    prepare_g3_cohort_review,review_g3_money_exports,review_g3_cohort_records,review_g3_cohort_evidence,
)
from test_execution_workbench_g3 import setup,money_row,money_export,alloc
from test_execution_workbench_cohort import fixture

REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)
EMPTY=sha256(b"").hexdigest()
MISSING=((None,"VERIFIED_REFERENCE_MISSING"),(EMPTY,"VERIFIED_REFERENCE_EMPTY"))


def context(rev):
    p,e,_,d,g3=setup()
    scope=dict(g3,source_revision=rev)
    plan=prepare_g3_cohort_review(p,e,d,scope)
    q=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and
           q["args"][0]["opportunityId"]=="opp-two")
    _,_,_,rows=fixture()
    return p,e,d,scope,q,[dict(r,customer_payments=r["settled_receipts"]) for r in rows]


def receipt(rid,kind,digest,amount=5000):
    return dict(money_row(rid,kind,amount,opp="opp-two",ref="placeholder",
                          available="2026-12-26T12:00:02Z" if kind=="SETTLEMENT" else None),
                verifiedReferenceSha256=digest)


class NativeMissingReferenceTests(unittest.TestCase):
    def test_exact_missing_receipt_held_with_single_source_task(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            for kind in ("CUSTOMER_PAYMENT","SETTLEMENT"):
                for digest,flag in MISSING:
                    with self.subTest(rev=rev,kind=kind,digest=digest):
                        row=receipt("receipt",kind,digest)
                        cost=money_row("cost","COST",100,opp="opp-two",ref="cost")
                        ex=money_export(q,[row,cost])
                        allocations=[alloc("receipt","v1",5000),alloc("cost","v1",100)]
                        m=review_g3_money_exports(p,e,d,scope,[ex],allocations)
                        r=m["row_reviews"][0]
                        self.assertIn(flag,r["flags"])
                        u=next(u for u in m["units"] if u["unit_id"]=="v1")
                        self.assertIsNone(u["context_allocated_cents"][kind])
                        self.assertEqual(u["held_allocated_cents"][kind],5000)
                        self.assertEqual(u["context_allocated_cents"]["COST"],100)
                        for aa in (allocations,[]):
                            rec=review_g3_cohort_records(p,e,d,scope,[ex],aa,records)
                            joined=review_g3_cohort_evidence(p,e,d,scope,[ex],aa,[],[],records)
                            self.assertEqual(rec["review_route"],"RECONCILE_MONEY_RECEIPT_IDENTITY")
                            self.assertIsNone(rec["conditional_comparison"])
                            self.assertIsNone(joined["conditional_comparison"])
                            tasks=[t for t in joined["review_tasks"] if t["action"]=="RECONCILE_MONEY_RECEIPT_IDENTITY"]
                            self.assertEqual(len(tasks),1)
                            task=tasks[0]["scope"]
                            self.assertEqual(task["identity_sha256"],digest)
                            self.assertEqual(task["row_ids"],["receipt"])
                            self.assertEqual(task["flag"],flag)
                            self.assertEqual(task["rows"][0]["row_fingerprint"],r["row_fingerprint"])
                            self.assertFalse(joined["best_proven"])

    def test_missing_rows_not_equivalent_and_valid_coverage_preserved(self):
        for rev in REVISIONS:
            p,e,d,scope,q,records=context(rev)
            for digest,flag in MISSING:
                valid=receipt("valid","SETTLEMENT",sha256(b"provider-exact").hexdigest())
                a=receipt("a","SETTLEMENT",digest,100)
                b=receipt("b","SETTLEMENT",digest,200)
                ex=money_export(q,[valid,a,b])
                allocations=[alloc("valid","v1",5000)]
                r=review_g3_cohort_evidence(p,e,d,scope,[ex],allocations,[],[],records)
                groups=r["money_review"]["receipt_identity_review_groups"]
                self.assertEqual([(g["flag"],g["row_ids"]) for g in groups],[(flag,["a"]),(flag,["b"])])
                self.assertIsNotNone(r["conditional_comparison"])
                self.assertFalse(r["best_proven"])
                self.assertEqual(r["money_review"]["row_count"],3)

    def test_legacy_missing_reference_route_not_rewritten(self):
        for rev in (G3_REVISION,*G3_DEPLOYED_CONTRACT_REVISIONS):
            p,e,d,scope,q,records=context(rev)
            row=receipt("legacy","SETTLEMENT",None)
            r=review_g3_cohort_records(p,e,d,scope,[money_export(q,[row])],[alloc("legacy","v1",5000)],records)
            self.assertNotEqual(r["review_route"],"RECONCILE_MONEY_RECEIPT_IDENTITY")
