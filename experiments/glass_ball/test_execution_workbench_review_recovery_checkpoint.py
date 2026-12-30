"""Append-only offline recovery checkpoints. All inputs are labeled fixtures."""
from copy import deepcopy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_cli import dispatch
from test_execution_workbench_review_recovery import setup, failure, result, recovery


def batch(results=(), attempts=(), resolutions=()):
    return dict(results=list(results),failure_attempts=list(attempts),
                context_resolutions=list(resolutions))


def config(c, **kw):
    return dict(expected_fingerprint=c["collection_fingerprint"],max_chars=96,
                overlap_chars=8,max_next_windows=2,max_transient_attempts=2,**kw)


def start(r,d,c,b,**kw):
    from execution_workbench_review_recovery_checkpoint import start_window_recovery_checkpoint
    return start_window_recovery_checkpoint(r,d,c,options=config(c,**kw),batch=b)


def append(r,d,c,p,b,**kw):
    from execution_workbench_review_recovery_checkpoint import append_window_recovery_checkpoint
    return append_window_recovery_checkpoint(r,d,c,checkpoint=p,batch=b,
                expected_checkpoint_fingerprint=kw.get("expected",p["checkpoint_fingerprint"]))


class RecoveryCheckpointTests(unittest.TestCase):
    def test_incremental_batch_exact_replay_and_idempotent_resume(self):
        r,d,c,ws,reader=setup();w=ws[0];rid,other,*_=w["review_ids"]
        a=failure(w,[rid],"empty","EMPTY_RESPONSE")
        b=failure(w,[other],"transport","TRANSIENT_TRANSPORT")
        x=start(r,d,c,batch(attempts=[a,a]))
        y=append(r,d,c,x,batch(attempts=[b]))
        z=append(r,d,c,y,batch(results=[result(w,other,"NEEDS_CONTEXT")]))
        self.assertEqual(z["recovery"],recovery(r,d,c,[a,a,b],[result(w,other,"NEEDS_CONTEXT")]))
        self.assertEqual(z["parent_checkpoint_fingerprint"],y["checkpoint_fingerprint"])
        self.assertEqual(z["metrics"]["batches"],3)
        self.assertEqual(z["metrics"]["submitted_failed_attempts"],3)
        self.assertEqual(z["recovery"]["metrics"]["duplicate_failed_attempts"],1)
        self.assertEqual(z["recovery"]["holds"][0]["review_id"],rid)
        self.assertEqual(z,append(r,d,c,z,batch(attempts=[b])))
        self.assertEqual(z,append(r,d,c,z,batch(results=[result(w,other,"NEEDS_CONTEXT")])))
        self.assertEqual(reader.reads,[w["url"]])
        self.assertFalse(z["execution_authorized"])

    def test_stale_tampered_and_rehashed_prior_fail_closed(self):
        r,d,c,ws,_=setup();w=ws[0];rid=w["review_ids"][0]
        x=start(r,d,c,batch(attempts=[failure(w,[rid],"policy","ACCESS_OR_POLICY")]))
        delta=batch(results=[result(ws[1],rid)])
        with self.assertRaises(ValueError):append(r,d,c,x,delta,expected="wrong")
        for change in ("history","recovery","metrics","options"):
            q=deepcopy(x)
            if change=="history":q["batches"][0]["batch"]["failure_attempts"].clear()
            if change=="recovery":q["recovery"]["holds"].clear()
            if change=="metrics":q["metrics"]["batches"]=99
            if change=="options":q["options"]["max_transient_attempts"]=10
            with self.subTest(change=change),self.assertRaises(ValueError):
                append(r,d,c,q,delta,expected=x["checkpoint_fingerprint"])
            q["checkpoint_fingerprint"]=_fingerprint({k:v for k,v in q.items() if k!="checkpoint_fingerprint"})
            with self.subTest(change="rehashed "+change),self.assertRaises(ValueError):
                append(r,d,c,q,delta)
        # Collection scope cannot change, even with fresh expected checkpoint digest.
        r2,d2,c2,_,_=setup("Another fixture")
        with self.assertRaises(ValueError):append(r2,d2,c2,x,delta)

    def test_competing_delta_and_repeated_failure_preserve_history(self):
        r,d,c,ws,_=setup();w=ws[0];rid=w["review_ids"][0]
        a=failure(w,[rid],"first","TRANSIENT_TRANSPORT")
        b=failure(w,[rid],"second","TRANSIENT_TRANSPORT")
        p=start(r,d,c,batch(attempts=[a]))
        q=append(r,d,c,p,batch(attempts=[a,b]))
        self.assertEqual(q["recovery"]["holds"][0]["route"],"RETRY_LIMIT_REACHED")
        self.assertEqual(q["recovery"]["metrics"]["duplicate_failed_attempts"],1)
        before=deepcopy(q)
        with self.assertRaises(ValueError):
            append(r,d,c,q,batch(attempts=[{**a,"reason":"competing"}]))
        self.assertEqual(q,before)
        x=append(r,d,c,q,batch(results=[result(w,rid)]))
        with self.assertRaises(ValueError):
            append(r,d,c,x,batch(results=[result(w,rid,"NEEDS_CONTEXT")]))
        self.assertEqual(x["recovery"]["metrics"]["failed_with_recorded_associations"],1)

    def test_cli_exact_and_detached_across_mechanisms(self):
        for mechanism in ("Fixture physical delivery","Fixture subscription","Fixture licensed access"):
            r,d,c,ws,reader=setup(mechanism);w=ws[0];rid=w["review_ids"][0]
            b=batch(attempts=[failure(w,[rid],"unknown","UNKNOWN_FAILURE")])
            p=start(r,d,c,b,next_policy="PRIORITY_SHORTEST_SCOPE")
            self.assertEqual(p,dispatch(dict(operation="start_window_recovery_checkpoint",
                request=r,directives=d,collection=c,options=config(c,next_policy="PRIORITY_SHORTEST_SCOPE"),batch=b)))
            delta=batch(results=[result(ws[1],rid)])
            q=append(r,d,c,p,delta)
            self.assertEqual(q,dispatch(dict(operation="append_window_recovery_checkpoint",
                request=r,directives=d,collection=c,checkpoint=p,batch=delta,
                expected_checkpoint_fingerprint=p["checkpoint_fingerprint"])))
            self.assertEqual(q["recovery"],recovery(r,d,c,b["failure_attempts"],delta["results"],
                next_policy="PRIORITY_SHORTEST_SCOPE"))
            prior=deepcopy(p);original=deepcopy(delta)
            q["batches"][0]["batch"]["failure_attempts"][0]["review_ids"].clear()
            q["batches"][1]["batch"]["results"].clear()
            self.assertEqual(p,prior);self.assertEqual(delta,original)
            self.assertEqual(len(reader.reads),1)

    def test_context_hold_resolution_requires_exact_new_original_observation(self):
        r,d,c,ws,_=setup();first,second=ws[:2];rid=first["review_ids"][0]
        a=result(first,rid,"NEEDS_CONTEXT")
        b=result(second,rid,"OBSERVED")
        start_at=first["end"]+1;end=start_at+5
        b["observations"]=[dict(start=start_at,end=end,quote=second["text"][start_at-second["start"]:end-second["start"]],
            classification="SUPPORTS_CONTEXT",claim="Fixture new detail",decision_effect="Fixture context")]
        p=start(r,d,c,batch(results=[a]))
        q=append(r,d,c,p,batch(results=[b]))
        progress=q["recovery"]["canonical_progress"]
        oid=progress["observations"][0]["observation_id"]
        resolution=dict(window_index=first["index"],window_id=first["window_id"],review_id=rid,
            expected_result_fingerprint=_fingerprint(a),context_observation_ids=[oid],reason="Fixture explicit context")
        self.assertEqual(progress["metrics"]["context_hold_associations"],1)
        with self.assertRaises(ValueError):append(r,d,c,p,batch(resolutions=[resolution]))
        z=append(r,d,c,q,batch(resolutions=[resolution]))
        self.assertEqual(z["recovery"]["canonical_progress"]["metrics"]["context_hold_associations"],0)
        self.assertEqual(z["recovery"]["canonical_progress"]["metrics"]["resolved_context_hold_associations"],1)
        self.assertEqual(z["recovery"]["canonical_progress"]["results"],progress["results"])
        self.assertEqual(z,append(r,d,c,z,batch(resolutions=[resolution])))
        self.assertEqual(z["metrics"]["submitted_context_resolutions"],1)

    def test_bad_inputs_and_batch_bounds(self):
        r,d,c,ws,_=setup();w=ws[0];rid=w["review_ids"][0]
        for bad in [dict(results=[],failure_attempts=[]),batch(results=[result(w,rid)]*8193),
                    dict(results=[],failure_attempts=[],context_resolutions="not list")]:
            with self.subTest(),self.assertRaises(ValueError):start(r,d,c,bad)
        p=start(r,d,c,batch())
        with self.assertRaises(ValueError):append(r,d,c,p,batch(results=[result(w,rid)]*8193))
        # Malformed or conflicting delta may not mutate checkpoint.
        prior=deepcopy(p)
        with self.assertRaises(ValueError):append(r,d,c,p,batch(attempts=[{"bogus":True}]))
        self.assertEqual(p,prior)

if __name__=="__main__":
    unittest.main()
