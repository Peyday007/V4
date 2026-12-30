"""Synthetic/captured engineering failure classes only; no commercial investigation."""
from copy import deepcopy
import hashlib
import unittest

from execution_workbench_cli import dispatch
from execution_workbench_sources import collect, reconcile_review_windows
from test_execution_workbench_review_windows import windows
from test_execution_workbench import request, run
from test_execution_workbench_sources import A, B, Reader


def setup(mechanism="Fixture service"):
    req = request(mechanism, "Fixture buyers", "Fixture offer")
    ds = [dict(task_id=t["task_id"], alternative=None, urls=[A])
          for t in run(req)["next_tasks"]]
    reader = Reader({A: "Synthetic source text. " * 15})
    c = collect(req, ds, reader=reader)
    ws = windows(req, ds, c, max_chars=96, overlap_chars=8,
                 start_window=0, max_windows=20)["windows"]
    return req, ds, c, ws, reader


def result(w, rid, disposition="NO_RELEVANT_CONTEXT"):
    return dict(window_index=w["index"], window_id=w["window_id"], review_id=rid,
                disposition=disposition, reason="Fixture explicit review", observations=[])


def failure(w, rids, name, classification):
    return dict(window_index=w["index"], window_id=w["window_id"], review_ids=list(rids),
                attempt_receipt_sha256=hashlib.sha256(name.encode()).hexdigest(),
                failure_class=classification, reason="Fixture transport outcome: "+name)


def opts(c, results=(), **kw):
    return dict(expected_fingerprint=c["collection_fingerprint"], max_chars=96,
                overlap_chars=8, results=list(results), max_next_windows=2, **kw)


def recovery(req, ds, c, attempts=(), results=(), **kw):
    from execution_workbench_review_recovery import prepare_window_review_recovery
    options=opts(c, results, **kw)
    canonical=reconcile_review_windows(req, ds, c, **options)
    return prepare_window_review_recovery(req, ds, c, **options,
                expected_progress_fingerprint=canonical["progress_fingerprint"],
                failure_attempts=list(attempts), max_transient_attempts=2)


class ReviewRecoveryTests(unittest.TestCase):
    def test_failed_scope_does_not_mark_reviewed_or_block_sibling(self):
        req,ds,c,ws,reader=setup()
        w=ws[0]; rid,other,*_=w["review_ids"]
        a=failure(w,[rid],"empty max-token response","EMPTY_RESPONSE")
        p=recovery(req,ds,c,[a,a])
        self.assertEqual(p["metrics"]["unique_failed_attempts"],1)
        self.assertEqual(p["metrics"]["duplicate_failed_attempts"],1)
        self.assertEqual(p["metrics"]["held_unseen_associations"],1)
        self.assertEqual(p["canonical_progress"]["metrics"]["recorded_associations"],0)
        self.assertEqual(p["canonical_progress"]["metrics"]["unseen_associations"],len(ws)*len(w["review_ids"]))
        self.assertEqual(p["holds"][0]["route"],"REPAIR_REVIEW_INPUT_OR_ROUTE")
        self.assertNotIn(rid,p["next_ready_windows"][0]["pending_review_ids"])
        self.assertIn(other,p["next_ready_windows"][0]["pending_review_ids"])
        self.assertFalse(p["execution_authorized"])
        self.assertEqual(p["findings"],[])
        self.assertEqual(reader.reads,[A])

    def test_retry_ceiling_and_success_preserve_original_failure(self):
        req,ds,c,ws,_=setup()
        w=ws[0]; rid=w["review_ids"][0]
        a=failure(w,[rid],"first transient","TRANSIENT_TRANSPORT")
        b=failure(w,[rid],"second transient","TRANSIENT_TRANSPORT")
        p=recovery(req,ds,c,[a])
        self.assertEqual(p["metrics"]["retryable_unseen_associations"],1)
        self.assertEqual(p["next_ready_windows"][0]["retry_review_ids"],[rid])
        q=recovery(req,ds,c,[a,b])
        self.assertEqual(q["holds"][0]["route"],"RETRY_LIMIT_REACHED")
        self.assertEqual(q["metrics"]["retryable_unseen_associations"],0)
        r=recovery(req,ds,c,[a,b],[result(w,rid,"NEEDS_CONTEXT")])
        self.assertEqual(r["holds"],[])
        self.assertEqual(r["metrics"]["failed_with_recorded_associations"],1)
        self.assertEqual(len(r["failure_attempts"]),2)
        self.assertEqual(r["canonical_progress"]["metrics"]["context_hold_associations"],1)

    def test_strict_original_scope_and_receipt_identity(self):
        req,ds,c,ws,_=setup()
        w=ws[0]; rid=w["review_ids"][0]
        a=failure(w,[rid],"fixture","TRUNCATED_RESPONSE")
        for update in [dict(window_id="bad"),dict(review_ids=["not present"]),
                       dict(window_index=True),dict(failure_class="UNTRUE_SOURCE"),
                       dict(attempt_receipt_sha256="bad"),dict(review_ids=[rid,rid])]:
            with self.subTest(update=update),self.assertRaises(ValueError):
                recovery(req,ds,c,[{**a,**update}])
        with self.assertRaises(ValueError):
            recovery(req,ds,c,[a,{**a,"reason":"different"}])

    def test_multiple_mechanisms_exact_denominator_and_competent_reference(self):
        for mechanism in ("Fixture per-use rental","Fixture monthly service","Fixture digital license"):
            req,ds,c,ws,reader=setup(mechanism)
            rids=ws[0]["review_ids"]
            attempts=[failure(ws[0],rids,"truncated","TRUNCATED_RESPONSE"),
                      failure(ws[1],[rids[0]],"quota","BUDGET_OR_QUOTA"),
                      failure(ws[2],[rids[1]],"malformed","MALFORMED_RESPONSE")]
            before=deepcopy(c)
            p=recovery(req,ds,c,attempts)
            held={(a["window_index"],rid) for a in attempts for rid in a["review_ids"]}
            ready=[(w["index"],[r for r in w["review_ids"] if (w["index"],r) not in held])
                   for w in ws]
            ready=[(i,rs) for i,rs in ready if rs][:2]
            self.assertEqual([(w["index"],w["pending_review_ids"]) for w in p["next_ready_windows"]],ready)
            self.assertEqual(p["metrics"]["held_unseen_associations"],len(held))
            self.assertEqual(p["metrics"]["ready_unseen_associations"]+len(held),
                             p["canonical_progress"]["metrics"]["unseen_associations"])
            self.assertEqual(c,before); self.assertEqual(reader.reads,[A])
            options=opts(c)
            self.assertEqual(p,dispatch(dict(operation="prepare_window_review_recovery",
                request=req,directives=ds,collection=c,**options,
                expected_progress_fingerprint=p["canonical_progress"]["progress_fingerprint"],
                failure_attempts=attempts,max_transient_attempts=2)))

    def test_existing_priority_and_completion_context_are_unchanged(self):
        req,ds,c,ws,_=setup()
        w=ws[0];rid=w["review_ids"][0]
        contrary=result(w,rid,"OBSERVED")
        contrary["observations"]=[dict(start=w["start"],end=w["start"]+9,
            quote=w["text"][:9],classification="CONTRADICTS",claim="Fixture exception",
            decision_effect="Retain contrary context")]
        a=failure(w,[rid],"empty","EMPTY_RESPONSE")
        p=recovery(req,ds,c,[a],[contrary],next_policy="PRIORITY_SHORTEST_SCOPE")
        expected=reconcile_review_windows(req,ds,c,**opts(c,[contrary],next_policy="PRIORITY_SHORTEST_SCOPE"))
        self.assertEqual(p["canonical_progress"],expected)
        self.assertEqual(p["metrics"]["failed_with_recorded_associations"],1)
        self.assertEqual(p["canonical_progress"]["observations"][0]["classification"],"CONTRADICTS")
        self.assertEqual([r["contrary_observations"] for r in expected["associations"]
                          if r["review_id"]==rid],[1])
        q=recovery(req,ds,c,next_policy="PRIORITY_SHORTEST_SCOPE")
        self.assertEqual([{k:v for k,v in w.items() if k!="retry_review_ids"}
                          for w in q["next_ready_windows"]],q["canonical_progress"]["next_windows"])

    def test_all_failed_and_missing_scope_preserved(self):
        from test_execution_workbench_sources import inputs
        req,ds=inputs()
        reader=Reader({A:"Synthetic partial source. "*15,B:None})
        c=collect(req,ds,reader=reader)
        ws=windows(req,ds,c,max_chars=96,overlap_chars=8,start_window=0,max_windows=20)["windows"]
        a=[failure(w,w["review_ids"],str(w["index"]),"UNKNOWN_FAILURE") for w in ws]
        p=recovery(req,ds,c,a)
        self.assertEqual(p["metrics"]["held_unseen_associations"],p["canonical_progress"]["metrics"]["unseen_associations"])
        self.assertEqual(p["next_ready_windows"],[])
        self.assertEqual(p["canonical_progress"]["missing_reads"],c["missing_reads"])
        self.assertEqual(p["canonical_progress"]["unassigned_pending_tasks"],c["unassigned_pending_tasks"])
        before=deepcopy(c);orig=deepcopy(a)
        p["failure_attempts"][0]["review_ids"].clear()
        self.assertEqual(a,orig); self.assertEqual(c,before)

    def test_hard_failure_never_cleared_by_transient_and_stale_progress_rejected(self):
        req,ds,c,ws,_=setup()
        w=ws[0];rid=w["review_ids"][0]
        a=failure(w,[rid],"policy","ACCESS_OR_POLICY")
        b=failure(w,[rid],"transient","TRANSIENT_TRANSPORT")
        p=recovery(req,ds,c,[a,b])
        self.assertEqual(p["holds"][0]["route"],"WAIT_FOR_AUTHORIZED_ACCESS_OR_POLICY")
        from execution_workbench_review_recovery import prepare_window_review_recovery
        with self.assertRaises(ValueError):
            prepare_window_review_recovery(req,ds,c,**opts(c),expected_progress_fingerprint="wrong",
                                            failure_attempts=[a],max_transient_attempts=2)

if __name__=="__main__":
    unittest.main()
