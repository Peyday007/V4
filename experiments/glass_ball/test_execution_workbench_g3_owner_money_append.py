"""Controlled staged scoped money capture append checks; no native reads."""
import copy
from pathlib import Path
import tempfile
import unittest
from execution_workbench_g3 import prepare_g3_cohort_review,review_g3_cohort_evidence
from execution_workbench_g3_owner_exports import project_owner_money_exports
from execution_workbench_g3_owner_intake import review_owner_projection_receipts
from execution_workbench_g3_owner_manifest import prepare_owner_capture_requests
from test_execution_workbench_g3_owner_total import context,wrapper
from test_execution_workbench_g3_owner_intake import raw,rehash
from test_execution_workbench_g3_owner_cli import raw_write
from test_execution_workbench_g3_owner_money_exports import REVISIONS,native

def wrapped(batch,append=False):
    return dict(wrapper(batch),operation="append_owner_money_captures" if append else "project_owner_money_exports")

class OwnerMoneyAppendTests(unittest.TestCase):
    def test_multistage_empty_and_exact_project_context_parity(self):
        from execution_workbench_g3_owner_append import append_owner_money_captures
        for rev in REVISIONS:
            p,e,d,s,caps,pc,q,records,c=context(rev)
            s=dict(s,bindings=s["bindings"]+[dict(unit_id="v2",opportunity_id="opp-three",binding_receipt_id=None,contact_action_ids=[])])
            plan=prepare_g3_cohort_review(p,e,d,s);rq=next(q for q in plan["source_requests"] if q["function"]=="entriesOfKinds" and q["args"][0]["opportunityId"]=="opp-three")
            caps=caps+[dict(caps[0],request_id=rq["request_id"],native_rows=[])]
            # Start with project-only prior, then append three distinct scopes.
            initial=project_owner_money_exports(p,e,d,s,[],project_cost_capture=pc,project_total_capture=c)
            receipts=[raw(wrapped(initial))]
            for cap in caps:
                result=append_owner_money_captures(p,e,d,s,receipts[-1],[cap])
                receipts.append(raw(wrapped(result,True)))
            full=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc,project_total_capture=c)
            self.assertEqual({k:v for k,v in result.items() if k not in ("append_history","batch_projection_fingerprint")},
                             {k:v for k,v in full.items() if k!="batch_projection_fingerprint"})
            self.assertEqual([x["prior_money_count"] for x in result["append_history"]],[0,1,2])
            self.assertEqual([x["prior_file_sha256"] for x in result["append_history"]],[r[1] for r in receipts[:-1]])
            self.assertEqual(result["project_row_export"],initial["project_row_export"])
            self.assertEqual(result["project_total_export"],initial["project_total_export"])
            actual=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=receipts[-1])
            direct=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(wrapped(full)))
            self.assertEqual(actual["review"],direct["review"])
            self.assertFalse(actual["actual_receipts_authenticated"])
            manifest=prepare_owner_capture_requests(p,e,d,s,money_receipt=receipts[-1])
            self.assertFalse(any(x["request"]["function"]=="entriesOfKinds" and x["route"]=="REQUEST_IF_SOURCE_OWNER_AUTHORIZES" for x in manifest["scoped_requests"]))

    def test_later_conflict_duplicate_and_forged_prefix(self):
        from execution_workbench_g3_owner_append import append_owner_money_captures
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        cost=native("new-cost","COST","opp-two")
        pc=dict(pc,native_rows=pc["native_rows"]+[dict(cost,amountCents=999)],selected_cost_ids=pc["selected_cost_ids"]+["new-cost"])
        p0=raw(wrapped(project_owner_money_exports(p,e,d,s,[caps[0]],project_cost_capture=pc,project_total_capture=c)))
        cap=dict(caps[1],native_rows=caps[1]["native_rows"]+[cost])
        out=append_owner_money_captures(p,e,d,s,p0,[cap]);p1=raw(wrapped(out,True))
        r=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=p1)["review"]
        self.assertTrue(r["project_cost_row_review"]["asserted_context_contradiction"])
        self.assertIsNone(r["conditional_comparison"])
        for bad in ([],[caps[0]],[cap,cap],[dict(cap,request_id="0"*64)],[dict(cap,native_rows=[native("wrong","COST","opp-one")])]):
            with self.assertRaises(ValueError):append_owner_money_captures(p,e,d,s,p0,bad)
        with self.assertRaises(ValueError):append_owner_money_captures(p,e,d,s,(p0[0],"0"*64),[cap])
        with self.assertRaises(ValueError):append_owner_money_captures(p,e,d,s,p1,[cap])
        for k,v in (("prior_money_count",2),("prior_file_sha256","bad"),("prior_batch_projection_fingerprint","0"*64)):
            b=copy.deepcopy(wrapped(out,True));b["result"]["append_history"][0][k]=v
            with self.assertRaises(ValueError):prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(rehash(b)))
        with self.assertRaises(ValueError):prepare_owner_capture_requests(p,e,d,s,money_receipt=raw(wrapped(out)))

    def test_private_file_only_new_scope_and_no_clobber(self):
        from execution_workbench_g3_owner_cli import project_file
        p,e,d,s,caps,pc,q,records,c=context(REVISIONS[0])
        prior=wrapped(project_owner_money_exports(p,e,d,s,[caps[0]],project_cost_capture=pc,project_total_capture=c))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old=root/"prior.json";new=root/"new.json";output=root/"out.json"
            oldpin=raw_write(old,prior);before=old.read_bytes()
            pin=raw_write(new,dict(operation="append_owner_money_captures",packet=p,experiment=e,design=d,g3_scope=s,captures=[caps[1]]))
            r=project_file(new,pin,output,money_projection=old,money_sha256=oldpin)
            self.assertEqual(len(r["result"]["money_exports"]),2)
            self.assertEqual(old.read_bytes(),before)
            self.assertEqual(output.stat().st_mode&0o777,0o600)
            self.assertNotIn("private actor",output.read_text())
            with self.assertRaises(FileExistsError):project_file(new,pin,output,money_projection=old,money_sha256=oldpin)
            with self.assertRaises(ValueError):project_file(new,pin,root/"refused.json")
