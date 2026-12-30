"""Owner-local money batch tests, all rows synthetic."""
import unittest
from hashlib import sha256
from execution_workbench_g3 import (
    G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION,REFERENCE_IDENTITY_PROJECTION,
    prepare_g3_cohort_review,review_g3_cohort_evidence,project_g3_owner_money_row,_project_cost_owner_coverage,
)
from test_execution_workbench_g3_owner_exports import context,CAPTURE,AT
from test_execution_workbench_g3 import money_export
from test_execution_workbench_cohort import fixture

REVISIONS=(G3_CURRENT_REVISION,G3_ISOLATED_03AF_REVISION)

def native(rid,kind,opp="opp-one",reference=" padded reference "):
    return dict(id=rid,projectId="fixture-project",opportunityId=opp,commitmentId=None,
        idempotencyKey="private-"+rid,payloadFingerprint=sha256(rid.encode()).hexdigest(),
        kind=kind,amountCents=100,currency="USD",verifiedReference=reference,
        fundsAvailableAt=AT if kind=="SETTLEMENT" else None,occurredAt=AT,createdAt=AT,
        recordedBy="private actor",note="private note")

def batch_fixture(revision):
    p,e,d,s,_=context(revision);s=dict(s,reference_identity_projection=REFERENCE_IDENTITY_PROJECTION)
    plan=prepare_g3_cohort_review(p,e,d,s);requests={q["args"][0]["opportunityId"]:q for q in plan["source_requests"] if q["function"]=="entriesOfKinds"}
    q=requests["opp-one"];q2=requests["opp-two"];project=_project_cost_owner_coverage(plan)["bounded_row_context"]
    paid=native("paid","CUSTOMER_PAYMENT");cost=native("cost","COST");other=native("other","COST",None)
    capture=dict(request_id=q["request_id"],native_rows=[paid,cost],captured_at=CAPTURE,claimed_complete_history=True)
    second=dict(request_id=q2["request_id"],native_rows=[native("settle","SETTLEMENT","opp-two")],captured_at=CAPTURE,claimed_complete_history=True)
    pc=dict(request_id=project["request_id"],native_rows=[paid,cost,other,native("capital","CAPITAL_IN",None)],
            captured_at=CAPTURE,selected_cost_ids=["cost","other"])
    return p,e,d,s,[capture,second],pc,requests,project

class OwnerMoneyBatchTests(unittest.TestCase):
    def test_exact_scoped_and_bounded_project_export_join(self):
        from execution_workbench_g3_owner_exports import project_owner_money_exports
        for rev in REVISIONS:
            p,e,d,s,captures,pc,requests,q=batch_fixture(rev)
            out=project_owner_money_exports(p,e,d,s,captures,project_cost_capture=pc)
            expected=[money_export(requests[opp],[project_g3_owner_money_row(requests[opp],r)
                         for r in cap["native_rows"]]) for opp,cap in zip(("opp-one","opp-two"),captures)]
            expected_pc=money_export(q,[project_g3_owner_money_row(q,r) for r in pc["native_rows"] if r["id"] in pc["selected_cost_ids"]],complete=False)
            self.assertEqual(out["money_exports"],expected)
            self.assertEqual(out["project_row_export"],expected_pc)
            self.assertEqual(out["native_rows_supplied"],7)
            self.assertEqual(out["project_unselected_rows"],2)
            self.assertFalse(out["actual_receipts_authenticated"]);self.assertNotIn("private ",repr(out))
            _,_,_,rows=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
            r=review_g3_cohort_evidence(p,e,d,s,out["money_exports"],[],[],[],records,project_row_export=out["project_row_export"])
            old=review_g3_cohort_evidence(p,e,d,s,expected,[],[],[],records,project_row_export=expected_pc)
            self.assertEqual(r,old)
            self.assertEqual(r["project_cost_row_review"]["duplicate_scoped_row_ids"],["cost"])
            self.assertFalse(r["actual_receipts_authenticated"])
            self.assertFalse(out["project_row_export"]["claimed_complete_history"])

    def test_scope_and_selection_fail_closed(self):
        from execution_workbench_g3_owner_exports import project_owner_money_exports
        for rev in REVISIONS:
            p,e,d,s,captures,pc,requests,q=batch_fixture(rev)
            for bad in ([captures[0],captures[0]],[dict(captures[0],request_id=q["request_id"])],
                        [dict(captures[0],native_rows=[native("bad","COST","opp-two")])],
                        [captures[0],dict(captures[1],native_rows=[native("paid","COST","opp-two")])],
                        [dict(captures[0],native_rows=[native("dup","COST"),native("dup","COST")])],
                        [dict(captures[0],native_rows=[native("bad","COST")]*20001)]):
                with self.assertRaises(ValueError):project_owner_money_exports(p,e,d,s,bad)
            for bad in (dict(pc,selected_cost_ids=["paid"]),dict(pc,selected_cost_ids=["missing"]),
                        dict(pc,selected_cost_ids=["cost","cost"]),dict(pc,native_rows=[dict(pc["native_rows"][0],currency="EUR")]),
                        dict(pc,native_rows=[{k:v for k,v in pc["native_rows"][0].items() if k!="opportunityId"}]),
                        dict(pc,native_rows=[dict(pc["native_rows"][0],kind="UNKNOWN")]),
                        dict(pc,native_rows=pc["native_rows"]+[pc["native_rows"][0]]),
                        dict(pc,claimed_complete_history=True),
                        dict(pc,native_rows=[pc["native_rows"][0]]*2001)):
                with self.assertRaises(ValueError):project_owner_money_exports(p,e,d,s,captures,project_cost_capture=bad)
            with self.assertRaises(ValueError):
                project_owner_money_exports(p,e,d,{k:v for k,v in s.items() if k!="reference_identity_projection"},captures)

    def test_cross_capture_conflicts_preserve_actual_distinct_history(self):
        from execution_workbench_g3_owner_exports import project_owner_money_exports
        p,e,d,s,caps,pc,requests,q=batch_fixture(REVISIONS[0])
        pc["native_rows"][1]=dict(pc["native_rows"][1],amountCents=999)
        out=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc)
        self.assertEqual(out["money_exports"][0]["rows"][1]["amountCents"],100)
        self.assertEqual(out["project_row_export"]["rows"][0]["amountCents"],999)
        _,_,_,rows=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rows]
        r=review_g3_cohort_evidence(p,e,d,s,out["money_exports"],[],[],[],records,project_row_export=out["project_row_export"])
        self.assertTrue(r["project_cost_row_review"]["asserted_context_contradiction"])
        self.assertFalse(r["actual_receipts_authenticated"])


    def test_private_file_money_operation_exact(self):
        import json
        from pathlib import Path
        import tempfile
        from test_execution_workbench_g3_owner_cli import raw_write,run_cli
        from execution_workbench_g3_owner_exports import project_owner_money_exports
        for rev in REVISIONS:
            p,e,d,s,caps,pc,requests,q=batch_fixture(rev)
            env=dict(operation="project_owner_money_exports",packet=p,experiment=e,design=d,g3_scope=s,
                     captures=caps,project_cost_capture=pc)
            with tempfile.TemporaryDirectory() as folder:
                root=Path(folder);source=root/"input.json";target=root/"output.json";pin=raw_write(source,env)
                proc=run_cli(source,pin,target)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proc.stdout,"");self.assertEqual(proc.stderr,"")
                actual=json.loads(target.read_bytes())
                self.assertEqual(actual["result"],project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc))
                self.assertNotIn("private ",target.read_text())
