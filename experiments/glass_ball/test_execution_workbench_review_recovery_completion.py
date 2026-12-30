"""Original-round recovery completion and exact auxiliary receipt, offline fixtures."""
from copy import deepcopy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_archive import pack,append
from execution_workbench_cli import dispatch
from test_execution_workbench_window_completion import fixture,CUTOFF,WINDOWS
from test_execution_workbench_window_archive import records_for,archive_complete
from test_execution_workbench_review_progress import record,obs
from test_execution_workbench_review_recovery import failure
from test_execution_workbench_review_recovery_checkpoint import batch
from test_execution_workbench import request


def checkpoint(r, batches):
    from execution_workbench_review_recovery_checkpoint import start_window_recovery_checkpoint,append_window_recovery_checkpoint
    args=(r["active_request"],r["directives"],r["collection"])
    p=start_window_recovery_checkpoint(*args,options=dict(WINDOWS,max_next_windows=128,
        expected_fingerprint=r["collection"]["collection_fingerprint"],max_transient_attempts=2),batch=batches[0])
    for b in batches[1:]:
        p=append_window_recovery_checkpoint(*args,checkpoint=p,batch=b,
                                            expected_checkpoint_fingerprint=p["checkpoint_fingerprint"])
    return p


def chosen(p, classification="SUPPORTS_CONTEXT"):
    return [dict(review_id=o["review_id"],observation_id=o["observation_id"])
            for o in p["recovery"]["canonical_progress"]["observations"] if o["classification"]==classification]


def finish(a,r,p,selections=None,**kw):
    from execution_workbench_review_recovery_completion import complete_window_recovery_checkpoint_and_archive
    opts=dict(expected_archive_fingerprint=a["archive_fingerprint"],
            expected_round_fingerprint=r["round_fingerprint"],expected_checkpoint_fingerprint=p["checkpoint_fingerprint"],
            recheck_by=CUTOFF)
    return complete_window_recovery_checkpoint_and_archive(a,r,p,chosen(p) if selections is None else selections,**dict(opts,**kw))


def recover(a,s,**kw):
    from execution_workbench_review_recovery_completion import recover_window_recovery_receipt
    return recover_window_recovery_receipt(a,s,expected_archive_fingerprint=a["archive_fingerprint"],
        expected_receipt_fingerprint=kw.get("expected",s["receipt_fingerprint"]))


class RecoveryCompletionTests(unittest.TestCase):
    def test_exact_manual_archive_parity_with_duplicate_raw_history(self):
        for mechanism,buyer,offer in (("Fixture physical delivery","Stores","Delivery"),
            ("Fixture monthly service","Firms","Service"),("Fixture licensed access","Studios","License")):
            r,t,ws=fixture(req=request(mechanism,buyer,offer));a=pack([]);rid=ws[0]["review_ids"][0]
            rows=records_for(r);rows.insert(0,deepcopy(rows[0]))
            fail=failure(ws[0],[rid],"empty","EMPTY_RESPONSE")
            p=checkpoint(r,[batch(attempts=[fail,fail]),batch(results=rows[:2]),batch(results=rows[2:])])
            before=deepcopy((a,r,p))
            out=finish(a,r,p);manual=archive_complete(a,r,rows)
            self.assertEqual({k:v for k,v in out.items() if k!="window_recovery_receipt"},manual)
            s=out["window_recovery_receipt"]
            self.assertEqual(s["checkpoint"],p)
            self.assertEqual(s,recover(out["archive"],s))
            self.assertFalse(s["execution_authorized"])
            self.assertEqual(before,(a,r,p))
            self.assertEqual(out,dispatch(dict(operation="complete_window_recovery_checkpoint_and_archive",
                archive=a,round=r,checkpoint=p,selections=chosen(p),
                expected_archive_fingerprint=a["archive_fingerprint"],
                expected_round_fingerprint=r["round_fingerprint"],expected_checkpoint_fingerprint=p["checkpoint_fingerprint"],
                recheck_by=CUTOFF)))
            self.assertEqual(s,dispatch(dict(operation="recover_window_recovery_receipt",
                archive=out["archive"],receipt=s,expected_archive_fingerprint=out["archive"]["archive_fingerprint"],
                expected_receipt_fingerprint=s["receipt_fingerprint"])))
            s["checkpoint"]["batches"][0]["batch"]["failure_attempts"].clear()
            self.assertEqual(before,(a,r,p))

    def test_held_failure_does_not_become_support_and_contrary_cannot_disappear(self):
        r,t,ws=fixture();a=pack([]);rid=ws[0]["review_ids"][0]
        f=failure(ws[1],[rid],"truncated","TRUNCATED_RESPONSE")
        supportive=record(ws[0],rid,"OBSERVED",[obs(50,58)])
        p=checkpoint(r,[batch(results=[supportive],attempts=[f])])
        with self.assertRaisesRegex(ValueError,"unresolved window context"):finish(a,r,p)
        out=finish(a,r,p,[])
        self.assertEqual(out["window_recovery_receipt"]["checkpoint"]["recovery"]["holds"][0]["review_id"],rid)
        self.assertFalse(any(x["status"]=="CONTEXT_READY" and x["task_id"]==t["task_id"]
                             for x in out["completion"]["next_request"]["findings"]))
        contrary=record(ws[2],rid,"OBSERVED",[obs(100,108,"CONTRADICTS")])
        q=checkpoint(r,[batch(results=[supportive,contrary],attempts=[f])])
        with self.assertRaisesRegex(ValueError,"contrary"):finish(a,r,q)
        with self.assertRaisesRegex(ValueError,"contrary"):finish(a,r,q,[])
        done=finish(a,r,q,chosen(q,"CONTRADICTS"))
        self.assertEqual(next(x["status"] for x in done["completion"]["next_request"]["findings"] if x["task_id"]==t["task_id"]),"CONFLICT")

    def test_exact_scope_archive_and_rehashed_receipt_refused(self):
        r,t,ws=fixture();a=pack([]);p=checkpoint(r,[batch(results=records_for(r))])
        for kw in (dict(expected_archive_fingerprint="wrong"),dict(expected_round_fingerprint="wrong"),
                   dict(expected_checkpoint_fingerprint="wrong")):
            with self.subTest(kw=kw),self.assertRaises(ValueError):finish(a,r,p,**kw)
        out=finish(a,r,p);s=out["window_recovery_receipt"]
        for key in ("window_receipt_fingerprint","wave_fingerprint","round_fingerprint"):
            bad=deepcopy(s);bad[key]="0"*64
            bad["receipt_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="receipt_fingerprint"})
            with self.subTest(key=key),self.assertRaises(ValueError):recover(out["archive"],bad)
        bad=deepcopy(s);bad["checkpoint"]["recovery"]["findings"].append({"invented":True})
        bad["checkpoint"]["checkpoint_fingerprint"]=_fingerprint({k:v for k,v in bad["checkpoint"].items() if k!="checkpoint_fingerprint"})
        bad["checkpoint_fingerprint"]=bad["checkpoint"]["checkpoint_fingerprint"]
        bad["receipt_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="receipt_fingerprint"})
        with self.assertRaises(ValueError):recover(out["archive"],bad)
        with self.assertRaises(ValueError):recover(a,s)

    def test_duplicate_raw_history_cannot_be_replaced_by_same_canonical_progress(self):
        r,t,ws=fixture();rows=records_for(r)
        a=pack([]);p=checkpoint(r,[batch(results=[rows[0],*rows])])
        out=finish(a,r,p)
        q=checkpoint(r,[batch(results=[*rows,rows[0]])])
        self.assertEqual(p["recovery"]["canonical_progress"],q["recovery"]["canonical_progress"])
        changed=deepcopy(out["window_recovery_receipt"])
        changed["checkpoint"]=q;changed["checkpoint_fingerprint"]=q["checkpoint_fingerprint"]
        changed["receipt_fingerprint"]=_fingerprint({k:v for k,v in changed.items() if k!="receipt_fingerprint"})
        with self.assertRaisesRegex(ValueError,"duplicate submission history"):
            recover(out["archive"],changed)

    def test_explicit_context_resolution_and_missing_read_parity(self):
        from execution_workbench_archive import complete_window_review_and_archive
        r,t,ws=fixture(missing=True);a=pack([]);rid=ws[0]["review_ids"][0]
        first=record(ws[0],rid,"NEEDS_CONTEXT",[obs(50,58,"PARTIAL")])
        tail=record(ws[2],rid,"OBSERVED",[obs(100,108)])
        rows=[first,record(ws[1],rid),tail]
        p=checkpoint(r,[batch(results=rows)])
        oid=chosen(p)[0]["observation_id"]
        resolution=dict(window_index=ws[0]["index"],window_id=ws[0]["window_id"],review_id=rid,
            expected_result_fingerprint=_fingerprint(first),context_observation_ids=[oid],
            reason="Fixture distinct original context")
        q=checkpoint(r,[batch(results=rows),batch(resolutions=[resolution])])
        done=finish(a,r,q)
        manual=complete_window_review_and_archive(a,r,rows,chosen(q),
            expected_fingerprint=a["archive_fingerprint"],expected_round_fingerprint=r["round_fingerprint"],
            expected_progress_fingerprint=q["recovery"]["canonical_progress"]["progress_fingerprint"],
            **WINDOWS,max_next_windows=128,recheck_by=CUTOFF,context_resolutions=[resolution])
        self.assertEqual({k:v for k,v in done.items() if k!="window_recovery_receipt"},manual)
        self.assertTrue(done["completion"]["window_review_receipt"]["progress"]["missing_reads"])
        self.assertFalse(any(x["status"]=="CONTEXT_READY" and x["task_id"]==t["task_id"]
                             for x in done["completion"]["next_request"]["findings"]))
        self.assertEqual(recover(done["archive"],done["window_recovery_receipt"]),done["window_recovery_receipt"])

    def test_auxiliary_recoverable_after_ordinary_archive_extension(self):
        from execution_workbench_archive import complete_and_archive
        from execution_workbench_round import start
        from test_execution_workbench_round import OPTIONS
        from test_execution_workbench_sources import B,Reader
        from test_execution_workbench_review_progress import BODY
        r,t,ws=fixture();p=checkpoint(r,[batch(results=records_for(r))])
        out=finish(pack([]),r,p);a=out["archive"];s=out["window_recovery_receipt"]
        req=out["completion"]["next_request"]
        task=next(t for t in out["completion"]["workbench"]["next_tasks"] if not t["alternatives"])
        ds=[dict(task_id=task["task_id"],alternative=None,urls=[B])]
        r2=start(req,a,ds,**OPTIONS,source_reader=Reader({B:BODY}))
        done=complete_and_archive(a,r2,[],expected_fingerprint=a["archive_fingerprint"],recheck_by=CUTOFF)
        self.assertEqual(s,recover(done["archive"],s))
        self.assertEqual(s,recover(a,s))

if __name__=="__main__":
    unittest.main()
