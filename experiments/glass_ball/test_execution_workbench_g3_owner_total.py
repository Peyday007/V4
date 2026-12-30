"""Explicit native aggregate owner capture and intake; synthetic fixtures only."""
import copy
import unittest
import tempfile
import json
from pathlib import Path
from test_execution_workbench_g3_owner_cli import raw_write,run_cli
from execution_workbench_g3_owner_cli import project_file
from execution_intelligence import _fingerprint
from execution_workbench_g3 import prepare_g3_cohort_review,_project_cost_owner_coverage,review_g3_cohort_evidence
from execution_workbench_g3_owner_exports import project_owner_money_exports
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from test_execution_workbench_g3_owner_money_exports import batch_fixture,REVISIONS
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_cohort import fixture
from test_execution_workbench_g3_owner_exports import CAPTURE

def context(revision):
    p,e,d,s,caps,pc,_,_=batch_fixture(revision)
    q=_project_cost_owner_coverage(prepare_g3_cohort_review(p,e,d,s))["project_total_request"]
    _,_,_,rs=fixture()
    records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
    c=dict(request_id=q["request_id"],captured_at=CAPTURE,claimed_complete_as_of=True,
           native_totals_by_kind={"COST":200,"CUSTOMER_PAYMENT":100,"CAPITAL_IN":100})
    return p,e,d,s,caps,pc,q,records,c

def manual(q,c):
    result=dict(request_id=q["request_id"],source_revision=q["revision"],source_blob=q["blob"],
        project_id=q["project_id"],currency=q["currency"],cutoff=q["cutoff"],captured_at=c["captured_at"],
        claimed_complete_as_of=c["claimed_complete_as_of"],totals_by_kind=c["native_totals_by_kind"])
    return dict(result,export_fingerprint=_fingerprint(result))

def wrapper(batch):
    return dict(protocol="goal5_owner_local_projection_file_v1",operation="project_owner_money_exports",
                input_sha256="1"*64,result=batch)

class OwnerTotalTests(unittest.TestCase):
    def test_exact_manual_parity_and_sparse_unknown(self):
        for rev in REVISIONS:
            p,e,d,s,caps,pc,q,records,c=context(rev)
            prior=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc)
            for cap,project in ((caps,pc),(caps,None),([],None),([],pc)):
                batch=project_owner_money_exports(p,e,d,s,cap,project_cost_capture=project,project_total_capture=c)
                self.assertEqual(batch["project_total_export"],manual(q,c))
                self.assertEqual(batch["native_rows_supplied"],sum(len(x["native_rows"]) for x in cap)+(0 if project is None else len(project["native_rows"])))
                result=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapper(batch)))
                baseline=review_g3_cohort_evidence(p,e,d,s,batch["money_exports"],[],[],[],records,
                    project_row_export=batch.get("project_row_export"),project_total_export=manual(q,c))
                self.assertEqual(result["review"],baseline)
                self.assertEqual(result["owner_receipts"]["money"]["source_request_ids"][-1],q["request_id"])
                review=result["review"]["project_cost_total_review"]
                self.assertIsNone(review["kind_reviews"]["UNPAID_COMMITMENT"]["project_total_cents"])
                self.assertFalse(result["actual_receipts_authenticated"])
            self.assertEqual(prior,project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc,project_total_capture=None))

    def test_invalid_total_capture_and_duplicate_source_refused(self):
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        for bad in (dict(c,request_id=pc["request_id"]),dict(c,claimed_complete_as_of=1),
                    dict(c,native_totals_by_kind={"COST":-1}),dict(c,native_totals_by_kind={"COST":True}),
                    dict(c,native_totals_by_kind={"COST":2**53}),dict(c,native_totals_by_kind={"UNKNOWN":4}),
                    dict(c,native_totals_by_kind=[]),dict(c,raw_private_note="must not export")):
            with self.assertRaises(ValueError):
                project_owner_money_exports(p,e,d,s,caps,project_total_capture=bad)
        b=project_owner_money_exports(p,e,d,s,caps,project_total_capture=c)
        with self.assertRaises(ValueError):
            review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapper(b)),project_total_export=manual(q,c))
        for field,value in (("request_id",pc["request_id"]),("project_id","foreign"),("claimed_complete_as_of",1),("source_blob","0"*40)):
            bad=copy.deepcopy(wrapper(b));ex=bad["result"]["project_total_export"];ex[field]=value
            ex["export_fingerprint"]=_fingerprint({k:v for k,v in ex.items() if k!="export_fingerprint"})
            with self.assertRaises(ValueError):
                review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(rehash(bad)))

    def test_partial_and_contradictory_context_retained(self):
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        for complete,amount in ((True,99),(False,99),(True,150)):
            cap=dict(c,claimed_complete_as_of=complete,native_totals_by_kind={"COST":amount})
            b=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc,project_total_capture=cap)
            result=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapper(b)))["review"]
            review=result["project_cost_total_review"]
            self.assertEqual(review["asserted_context_contradiction"],complete)
            if complete:self.assertIsNone(result["conditional_comparison"])
            self.assertEqual(review["supplied_totals_by_kind"],{"COST":amount})


    def test_explicit_zero_early_capture_and_private_file_aggregate_only(self):
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        early=dict(c,captured_at="2026-01-01T00:00:00Z",native_totals_by_kind={"COST":0})
        # Even an explicitly asserted complete early total is partial at the cutoff.
        b=project_owner_money_exports(p,e,d,s,[],project_total_capture=early)
        result=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapper(b)))["review"]
        t=result["project_cost_total_review"]
        self.assertEqual(t["source_status"],"PARTIAL_OR_EARLY_PROJECT_TOTAL_CONTEXT")
        self.assertEqual(t["kind_reviews"]["COST"]["project_total_cents"],0)
        self.assertIsNone(t["kind_reviews"]["UNPAID_COMMITMENT"]["project_total_cents"])
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/"owner.json";projected=root/"projected.json";target=root/"review.json";out=root/"result.json"
            common=dict(packet=p,experiment=e,design=d,g3_scope=s)
            pin=raw_write(source,dict(common,operation="project_owner_money_exports",captures=[],
                                      project_cost_capture=None,project_total_capture=early))
            proc=run_cli(source,pin,projected)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(json.loads(projected.read_bytes())["result"],b)
            from hashlib import sha256
            digest=sha256(projected.read_bytes()).hexdigest()
            review_pin=raw_write(target,dict(common,operation="review_owner_projection_receipts",allocations=[],records=records))
            receipt=project_file(target,review_pin,out,money_projection=projected,money_sha256=digest)
            self.assertEqual(receipt["result"]["review"],result)
            self.assertEqual(out.stat().st_mode&0o777,0o600)
