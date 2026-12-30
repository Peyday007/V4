"""Exact minimized owner-file handoff; controlled synthetic evidence only."""
import copy
import json
import os
from hashlib import sha256
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_g3 import review_g3_cohort_evidence
from execution_workbench_g3_owner_exports import project_owner_journey_exports,project_owner_money_exports
from test_execution_workbench_g3_owner_money_exports import batch_fixture,native,REVISIONS
from test_execution_workbench_g3_owner_cli import envelope as journey_envelope,raw_write
from test_execution_workbench_cohort import fixture
from test_execution_workbench_g3 import alloc

CLI=Path(__file__).resolve().parent/"execution_workbench_g3_owner_cli.py"

def raw(receipt):
    body=json.dumps(receipt,separators=(",",":"),allow_nan=False).encode()
    return body,sha256(body).hexdigest()

def rehash(receipt):
    result=receipt["result"]
    result["batch_projection_fingerprint"]=_fingerprint({k:v for k,v in result.items() if k!="batch_projection_fingerprint"})
    return receipt

def context(revision):
    p,e,d,s,caps,pc,_,_=batch_fixture(revision)
    j=journey_envelope(revision)
    # Journey source requests retain exact scope and request identity under
    # normalized money opt-in; use same explicit scope for both projections.
    m=project_owner_money_exports(p,e,d,s,caps,project_cost_capture=pc)
    j=project_owner_journey_exports(p,e,d,s,j["captures"],dependent_captures=j["dependent_captures"])
    money=dict(protocol="goal5_owner_local_projection_file_v1",operation="project_owner_money_exports",
               input_sha256="1"*64,result=m)
    journey=dict(protocol="goal5_owner_local_projection_file_v1",operation="project_owner_journey_exports",
                 input_sha256="2"*64,result=j)
    _,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
    return p,e,d,s,records,money,journey

def direct(p,e,d,s,records,money,journey):
    m={} if money is None else money["result"]
    j={} if journey is None else journey["result"]
    return review_g3_cohort_evidence(p,e,d,s,m.get("money_exports",[]),[],j.get("base_exports",[]),
        j.get("event_exports",[]),records,project_row_export=m.get("project_row_export"),
        project_commitment_export=j.get("project_commitment_export"),include_paired_diagnostics=True)

class OwnerIntakeTests(unittest.TestCase):
    def test_join_exact_both_single_and_missing_context(self):
        from execution_workbench_g3_owner_intake import review_owner_projection_receipts
        for rev in REVISIONS:
            p,e,d,s,records,m,j=context(rev)
            for money,journey in ((m,j),(m,None),(None,j)):
                result=review_owner_projection_receipts(p,e,d,s,[],records,
                    money_receipt=None if money is None else raw(money),journey_receipt=None if journey is None else raw(journey),
                    include_paired_diagnostics=True)
                self.assertEqual(result["review"],direct(p,e,d,s,records,money,journey))
                self.assertFalse(result["actual_receipts_authenticated"])
                self.assertFalse(result["execution_authorized"])
                self.assertEqual(result["owner_receipts"]["money"] is None,money is None)
                self.assertEqual(result["owner_receipts"]["journey"] is None,journey is None)
                if money is not None:
                    self.assertEqual(result["owner_receipts"]["money"]["file_sha256"],raw(money)[1])
                self.assertNotIn("private ",repr(result))
            with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records)

    def test_content_mismatch_and_contradictory_metadata_refused(self):
        from execution_workbench_g3_owner_intake import review_owner_projection_receipts
        p,e,d,s,records,m,j=context(REVISIONS[0])
        bad=[dict(m,operation="project_owner_journey_exports"),dict(m,input_sha256="bad")]
        for key,value in (("execution_authorized",True),("actual_receipts_authenticated",True),("native_rows_supplied",999),
                          ("capture_receipts",[]),("project_unselected_rows",1000)):
            b=copy.deepcopy(m);b["result"][key]=value;bad.append(rehash(b))
        b=copy.deepcopy(m);b["result"]["capture_receipts"][0]["export_fingerprint"]="0"*64;bad.append(rehash(b))
        b=copy.deepcopy(m);b["result"]["money_exports"][0]["export_fingerprint"]="0"*64;bad.append(b)
        for b in bad:
            with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(b))
        b,digest=raw(m)
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=(b,"0"*64))
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(j))
        duplicate=b'{"protocol":"duplicate","protocol":"duplicate"}'
        with self.assertRaises(ValueError):
            review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=(duplicate,sha256(duplicate).hexdigest()))
        b=copy.deepcopy(j);b["result"]["capture_receipts"][0]["scope_excluded_rows"]=99
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,journey_receipt=raw(rehash(b)))
        b=copy.deepcopy(j);b["result"]["capture_receipts"][0]["projection_fingerprint"]="0"*64
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,journey_receipt=raw(rehash(b)))
        # A same-native-capture sibling is computed once, unlike a different
        # later money sample; even a self-rehashed impossible wrapper fails.
        from execution_workbench_g3_owner_exports import _journey_projection_receipt
        b=copy.deepcopy(j);br=b["result"];project=br["project_commitment_export"]
        project["rows"][0]["amountCents"]+=1
        project["export_fingerprint"]=_fingerprint({k:v for k,v in project.items() if k!="export_fingerprint"})
        scoped=next(x for x in br["base_exports"] if x["request_id"]==project["request_id"])
        summary=next(x for x in br["capture_receipts"] if x["request_id"]==project["request_id"])
        summary["projection_fingerprint"]=_journey_projection_receipt(scoped,summary["native_rows_supplied"],
            summary["distinct_rows_projected"],summary["scope_excluded_rows"],summary["other_currency_rows"],project)["projection_fingerprint"]
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,journey_receipt=raw(rehash(b)))
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,dict(s,source_revision=REVISIONS[1]),[],records,money_receipt=raw(m))

    def test_empty_unbound_receipt_is_not_source_proof(self):
        from execution_workbench_g3_owner_intake import review_owner_projection_receipts
        p,e,d,s,records,m,j=context(REVISIONS[0])
        empty=project_owner_money_exports(p,e,d,s,[])
        m["result"]=empty
        with self.assertRaises(ValueError):review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(m))
        _,_,_,_,caps,_,_,_=batch_fixture(REVISIONS[0])
        m["result"]=project_owner_money_exports(p,e,d,s,[dict(caps[0],native_rows=[],claimed_complete_history=False)])
        r=review_owner_projection_receipts(p,e,d,s,[],records,money_receipt=raw(m))
        self.assertEqual(r["review"],review_g3_cohort_evidence(p,e,d,s,m["result"]["money_exports"],[],[],[],records))
        self.assertFalse(r["actual_receipts_authenticated"])

    def test_conditional_control_kept_and_conflicting_later_project_held(self):
        from execution_workbench_g3_owner_intake import review_owner_projection_receipts
        for rev in REVISIONS:
            p,e,d,s,caps,pc,requests,q=batch_fixture(rev)
            _,_,_,rs=fixture();records=[dict(r,customer_payments=r["settled_receipts"]) for r in rs]
            settle=dict(native("settle","SETTLEMENT","opp-two","settlement-ref"),amountCents=5000)
            cost=native("cost","COST","opp-two","cost-ref")
            capture=dict(caps[1],native_rows=[settle,cost])
            allocations=[alloc("settle","v1",5000),alloc("cost","v1",100)]
            batch=project_owner_money_exports(p,e,d,s,[capture])
            m=dict(protocol="goal5_owner_local_projection_file_v1",operation="project_owner_money_exports",input_sha256="3"*64,result=batch)
            direct_good=review_g3_cohort_evidence(p,e,d,s,batch["money_exports"],allocations,[],[],records)
            self.assertIsNotNone(direct_good["conditional_comparison"])
            self.assertEqual(review_owner_projection_receipts(p,e,d,s,allocations,records,money_receipt=raw(m))["review"],direct_good)
            conflict=dict(pc,native_rows=[dict(cost,amountCents=999)],selected_cost_ids=["cost"])
            m["result"]=project_owner_money_exports(p,e,d,s,[capture],project_cost_capture=conflict)
            r=review_owner_projection_receipts(p,e,d,s,allocations,records,money_receipt=raw(m))["review"]
            self.assertIsNone(r["conditional_comparison"])
            self.assertTrue(r["project_cost_row_review"]["asserted_context_contradiction"])

    @unittest.skipUnless(all(hasattr(os,k) for k in ("O_NOFOLLOW","O_NONBLOCK","geteuid")),"POSIX")
    def test_cli_exact_private_files_and_no_clobber(self):
        p,e,d,s,records,m,j=context(REVISIONS[0])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);main=root/"review.json";money=root/"money.json";journey=root/"journey.json";target=root/"result.json"
            md=raw_write(money,m);jd=raw_write(journey,j)
            main_pin=raw_write(main,dict(operation="review_owner_projection_receipts",packet=p,experiment=e,design=d,g3_scope=s,
                                        allocations=[],records=records,include_paired_diagnostics=True))
            args=[sys.executable,str(CLI),"--input",str(main),"--sha256",main_pin,"--output",str(target),
                  "--money-projection",str(money),"--money-sha256",md,"--journey-projection",str(journey),"--journey-sha256",jd]
            proc=subprocess.run(args,capture_output=True,text=True,timeout=10)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(proc.stdout+proc.stderr,"")
            body=json.loads(target.read_bytes())
            self.assertEqual(body["result"]["review"],direct(p,e,d,s,records,m,j))
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            before=target.read_bytes()
            self.assertNotEqual(subprocess.run(args,capture_output=True,timeout=10).returncode,0)
            self.assertEqual(target.read_bytes(),before)
            target.unlink();money.chmod(0o644)
            proc=subprocess.run(args,capture_output=True,text=True,timeout=10)
            self.assertNotEqual(proc.returncode,0);self.assertFalse(target.exists())
            self.assertNotIn("private actor",proc.stderr)
            bad=subprocess.run([*args,"--PRIVATE-RAW-MARKER"],capture_output=True,text=True,timeout=10)
            self.assertNotEqual(bad.returncode,0);self.assertNotIn("PRIVATE-RAW-MARKER",bad.stderr)
            self.assertFalse(target.exists())
