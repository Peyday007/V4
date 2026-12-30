"""Exact caller-declared input repair; synthetic, not external authorization."""
from copy import deepcopy
import hashlib
import unittest

from execution_workbench_cli import dispatch
from execution_workbench_sources import reconcile_review_windows
from test_execution_workbench_review_recovery import setup,failure,result,opts
from test_execution_workbench_review_recovery_checkpoint import batch,config,start,append

def digest(s):return hashlib.sha256(s.encode()).hexdigest()

def repair(w,rid,attempt,label="fixture"):
    return dict(window_index=w["index"],window_id=w["window_id"],review_id=rid,
        failed_attempt_receipt_sha256=attempt["attempt_receipt_sha256"],
        repair_receipt_sha256=digest("repair "+label),
        corrected_input_sha256=digest("corrected input "+label),
        reason="Synthetic explicit input/route correction "+label)

def delta(*repairs,attempts=(),results=()):
    return dict(batch(attempts=attempts,results=results),failure_repairs=list(repairs))

def ready(p,w,rid):
    return any(x["index"]==w["index"] and rid in x["pending_review_ids"] for x in p["next_ready_windows"])

def raw(r,d,c,attempts,repairs,results=()):
    o=opts(c,results);p=reconcile_review_windows(r,d,c,**o)
    return dispatch(dict(operation="prepare_window_review_recovery",request=r,directives=d,collection=c,
        **o,expected_progress_fingerprint=p["progress_fingerprint"],failure_attempts=list(attempts),
        max_transient_attempts=2,failure_repairs=list(repairs)))

class InputFailureRepairTests(unittest.TestCase):
    def test_append_exact_repair_reopens_only_original_failed_association(self):
        for mech,cls in (("Fixture equipment rental","EMPTY_RESPONSE"),
                         ("Fixture subscription","TRUNCATED_RESPONSE"),
                         ("Fixture license","MALFORMED_RESPONSE")):
            with self.subTest(mechanism=mech):
                r,d,c,ws,reader=setup(mech);w=ws[0];rid,other,*_=w["review_ids"]
                a=failure(w,[rid,other],"bad invocation",cls)
                p=start(r,d,c,batch(attempts=[a]));before=deepcopy(p)
                self.assertFalse(ready(p["recovery"],w,rid))
                x=repair(w,rid,a,mech);q=append(r,d,c,p,delta(x));rec=q["recovery"]
                self.assertTrue(ready(rec,w,rid))
                self.assertFalse(ready(rec,w,other))
                self.assertEqual(rec["failure_attempts"],[a])
                self.assertEqual(rec["failure_repairs"],[x])
                self.assertEqual(rec["canonical_progress"],p["recovery"]["canonical_progress"])
                self.assertEqual(rec["findings"],[])
                row=next(x for x in rec["next_ready_windows"] if x["index"]==w["index"])
                self.assertEqual(row["repair_review_ids"],[rid])
                self.assertFalse(rec["execution_authorized"])
                self.assertEqual(q,append(r,d,c,q,delta(x)))
                self.assertEqual(rec,raw(r,d,c,[a],[x]))
                self.assertEqual(p,before)
                self.assertEqual(len(reader.reads),1)

    def test_new_failure_and_unrepaired_sibling_attempt_rehold(self):
        r,d,c,ws,_=setup();w=ws[0];rid=w["review_ids"][0]
        a=failure(w,[rid],"one","EMPTY_RESPONSE");b=failure(w,[rid],"two","MALFORMED_RESPONSE")
        x=repair(w,rid,a,"one");y=repair(w,rid,b,"two")
        p=start(r,d,c,batch(attempts=[a]));q=append(r,d,c,p,delta(x))
        self.assertTrue(ready(q["recovery"],w,rid))
        z=append(r,d,c,q,batch(attempts=[b]))
        self.assertFalse(ready(z["recovery"],w,rid))
        self.assertEqual(z["recovery"]["holds"][0]["unresolved_failure_attempt_receipt_sha256s"],[b["attempt_receipt_sha256"]])
        u=append(r,d,c,z,delta(y));self.assertTrue(ready(u["recovery"],w,rid))
        done=append(r,d,c,u,batch(results=[result(w,rid)]))
        self.assertFalse(ready(done["recovery"],w,rid))
        self.assertEqual(done["recovery"]["failure_repairs"],[x,y])

    def test_policy_budget_unknown_and_transient_ceiling_never_repaired(self):
        r,d,c,ws,_=setup();w=ws[0];rid=w["review_ids"][0]
        a=failure(w,[rid],"input","EMPTY_RESPONSE");x=repair(w,rid,a)
        for cls in ("ACCESS_OR_POLICY","BUDGET_OR_QUOTA","UNKNOWN_FAILURE","TRANSIENT_TRANSPORT"):
            f=failure(w,[rid],cls,cls)
            with self.subTest(cls=cls),self.assertRaises(ValueError):raw(r,d,c,[a,f],[repair(w,rid,f,cls)])
            if cls!="TRANSIENT_TRANSPORT":
                self.assertFalse(ready(raw(r,d,c,[a,f],[x]),w,rid))
        t=[failure(w,[rid],str(i),"TRANSIENT_TRANSPORT") for i in range(2)]
        rec=raw(r,d,c,[a,*t],[x])
        self.assertFalse(ready(rec,w,rid))
        self.assertEqual(rec["holds"][0]["route"],"RETRY_LIMIT_REACHED")

    def test_wrong_scope_digest_competing_repair_and_future_receipt_fail_closed(self):
        r,d,c,ws,_=setup();w=ws[0];rid,other,*_=w["review_ids"]
        a=failure(w,[rid],"input","EMPTY_RESPONSE");x=repair(w,rid,a)
        p=start(r,d,c,batch(attempts=[a]))
        for bad in (dict(x,review_id=other),dict(x,window_id="wrong"),dict(x,window_index=1),
                    dict(x,failed_attempt_receipt_sha256="0"*64),dict(x,repair_receipt_sha256=a["attempt_receipt_sha256"]),
                    dict(x,corrected_input_sha256="bad"),dict(x,reason="")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):append(r,d,c,p,delta(bad))
        with self.assertRaises(ValueError):start(r,d,c,delta(x,attempts=[a]))
        b=failure(w,[rid],"fresh","EMPTY_RESPONSE");y=repair(w,rid,b,"two")
        with self.assertRaises(ValueError):append(r,d,c,p,delta(y,attempts=[b]))
        q=append(r,d,c,p,delta(x))
        with self.assertRaises(ValueError):append(r,d,c,q,delta(dict(x,reason="changed repair")))
        z=append(r,d,c,q,batch(attempts=[b]))
        with self.assertRaises(ValueError):append(r,d,c,z,delta(dict(y,repair_receipt_sha256=x["repair_receipt_sha256"])))
        self.assertEqual(raw(r,d,c,[a],[x,x])["metrics"]["duplicate_failure_repairs"],1)

    def test_completed_archive_preserves_repair_journal_but_no_semantic_shortcut(self):
        from execution_workbench_archive import pack
        from test_execution_workbench_window_completion import fixture
        from test_execution_workbench_window_archive import records_for,archive_complete
        from test_execution_workbench_review_recovery_completion import checkpoint,finish,recover
        r,t,ws=fixture();w=ws[0];rid=w["review_ids"][0];a=pack([])
        f=failure(w,[rid],"review missing","TRUNCATED_RESPONSE");x=repair(w,rid,f)
        p=checkpoint(r,[batch(attempts=[f]),delta(x)])
        self.assertEqual(p["recovery"]["canonical_progress"]["observations"],[])
        rows=records_for(r)
        q=checkpoint(r,[batch(attempts=[f]),delta(x),batch(results=rows)])
        out=finish(a,r,q);manual=archive_complete(a,r,rows)
        self.assertEqual({k:v for k,v in out.items() if k!="window_recovery_receipt"},manual)
        self.assertEqual(out["window_recovery_receipt"]["checkpoint"],q)
        self.assertEqual(recover(out["archive"],out["window_recovery_receipt"]),out["window_recovery_receipt"])
        self.assertFalse(out["window_recovery_receipt"]["execution_authorized"])

if __name__=="__main__":unittest.main()
