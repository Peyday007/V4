"""Labeled synthetic source chronology and expiry regression fixtures."""
import unittest
from itertools import permutations
from execution_intelligence import _fingerprint
from execution_workbench_retention import merge_context
from execution_workbench_round import start
from execution_workbench_sources import collect
from test_execution_workbench_sources import inputs, Reader, A
from test_execution_workbench_round import notes
from test_execution_workbench_counterevidence import OPTS,CUTOFF

TIME="2026-12-25T01:00:00Z"

def wave(req,d,body,*,stamp=TIME,cutoff=CUTOFF,reviewed=True):
    c=collect(req,[d],reader=Reader({A:body}))
    c["captured_at"]=stamp
    c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
    return dict(request=req,directives=[d],collection=c,notes=notes(dict(collection=c)) if reviewed else [],
                expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff)

def pending(result,tid):
    return [p for row in result["unresolved"] if row["task_id"]==tid for p in row["pending"]]

class SimultaneousObservation(unittest.TestCase):
    def test_equal_time_failure_and_review_never_depends_on_archive_order(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        good=wave(req,d,"Reviewed fixture")
        missing=wave(req,d,None)
        for history in permutations([good,missing]):
            p=merge_context(req,list(history))
            self.assertEqual(len(pending(p,tid)),1)
            self.assertIn(tid,{t["task_id"] for t in p["workbench"]["next_tasks"]})
            reader=Reader({A:"Fresh retry fixture"})
            retry=start(req,list(history),[d],**OPTS,source_reader=reader)
            self.assertEqual(reader.reads,[A])
            self.assertEqual(len(retry["collection"]["review_items"]),1)
        later=wave(req,d,"Reviewed fixture",stamp="2026-12-25T01:00:01Z")
        self.assertFalse(pending(merge_context(req,[later,missing,good]),tid))

    def test_exact_same_body_review_supersedes_equal_time_unreviewed_regardless_order(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        good=wave(req,d,"Same fixture body")
        unread=wave(req,d,"Same fixture body",reviewed=False)
        for h in permutations([good,unread]):
            self.assertFalse(pending(merge_context(req,list(h)),tid))
            retry=start(req,list(h),[d],**OPTS,source_reader=Reader({}))
            self.assertIsNone(retry["collection"])

    def test_simultaneous_distinct_shared_bodies_hold_until_each_review_or_expiry(self):
        req,ds=inputs();tid=ds[2]["task_id"]
        original=wave(req,ds[2],"Original fixture")
        b=wave(req,ds[0],"Different fixture B",cutoff="2026-12-27T00:00:00Z")
        c=wave(req,ds[0],"Different fixture C",cutoff="2026-12-28T00:00:00Z")
        hashes=lambda xs:{x["text_sha256"] for x in xs}
        expected={x["collection"]["pages"][0]["text_sha256"] for x in [b,c]}
        for h in permutations([original,b,c]):
            self.assertEqual(hashes(pending(merge_context(req,list(h)),tid)),expected)
        checked=wave(req,ds[2],"Different fixture B",stamp="2026-12-25T01:00:01Z")
        self.assertEqual(hashes(pending(merge_context(req,[original,b,c,checked]),tid)),
                         {c["collection"]["pages"][0]["text_sha256"]})
        after_b=dict(req,as_of="2026-12-27T00:00:00Z")
        after_b_pending=pending(merge_context(after_b,[original,b,c]),tid)
        self.assertEqual(hashes([p for p in after_b_pending if "text_sha256" in p]),
                         {c["collection"]["pages"][0]["text_sha256"]})
        after_c=dict(req,as_of="2026-12-28T00:00:00Z")
        expired=pending(merge_context(after_c,[original,b,c]),tid)
        self.assertEqual({p["expired_text_sha256"] for p in expired},expected)
        self.assertTrue(all(p["reason"]=="EXPIRED_COMPETING_ORIGINAL_RECHECK_REQUIRED" for p in expired))

    def test_newer_expired_competing_body_prevents_old_cache_resurrection(self):
        from execution_workbench_cache import plan_reuse
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Old longer-cutoff body")
        newer=wave(req,ds[0],"New short-cutoff body",
                   stamp="2026-12-25T02:00:00Z",cutoff="2026-12-26T00:00:00Z")
        current=dict(merge_context(req,[old])["next_request"],as_of="2026-12-26T00:00:00Z")
        held=merge_context(current,[old,newer])
        self.assertEqual(pending(held,tid)[0]["reason"],"EXPIRED_COMPETING_ORIGINAL_RECHECK_REQUIRED")
        hold=held["findings"][0]
        self.assertEqual(hold["valid_until"],CUTOFF)
        self.assertEqual(hold["status"],"UNRESOLVED")
        self.assertEqual(plan_reuse(current,[d],[old,newer])["fresh_urls"],[A])
        reader=Reader({A:"Actually rechecked body"})
        retry=start(held["next_request"],[old,newer],[d],**OPTS,source_reader=reader)
        self.assertEqual(reader.reads,[A])
        from execution_workbench_round import complete
        out=complete(retry,notes(retry),recheck_by=CUTOFF)
        self.assertFalse(pending(out["merged"],tid) if "merged" in out else pending(merge_context(out["next_request"],out["waves"]),tid))
        self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})
        self.assertFalse(out["execution_authorized"])
        self.assertNotIn(hold,out["next_request"]["findings"])
        # A genuinely newer capture establishes its own active observation.
        fresh=wave(current,d,"Old longer-cutoff body",stamp="2026-12-26T01:00:00Z")
        replay=merge_context(current,[fresh,newer,old])
        self.assertFalse(pending(replay,tid))
        self.assertEqual(plan_reuse(current,[d],[old,newer,fresh])["fresh_urls"],[])


    def test_cached_review_cannot_clear_later_failed_original_read(self):
        from execution_workbench_cache import collect_reusing,plan_reuse
        from test_execution_workbench_cache import later_wave
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Old fixture body")
        missing=wave(req,d,None,stamp="2026-12-25T02:00:00Z")
        current=dict(req,as_of="2026-12-26T00:00:00Z")
        # Construct a reuse review from the old original alone, then replay the
        # full archive including the intervening failed read.
        cached=collect_reusing(current,[d],[old],reader=Reader({}))
        reused=later_wave(current,[d],cached)
        full=[old,missing,reused]
        self.assertTrue(pending(merge_context(current,full),tid))
        plan=plan_reuse(current,[d],full)
        self.assertEqual(plan["fresh_urls"],[A])
        r=Reader({A:"Newly available fixture"})
        retry=start(current,full,[d],**OPTS,source_reader=r)
        self.assertEqual(r.reads,[A])
        from execution_workbench_round import complete
        out=complete(retry,notes(retry),recheck_by=CUTOFF)
        self.assertFalse(pending(merge_context(out["next_request"],out["waves"]),tid))
        self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})

    def test_same_body_reuse_chooses_original_after_failure_not_earlier_cutoff(self):
        from execution_workbench_cache import plan_reuse
        from execution_workbench_round import complete
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Same body",cutoff="2026-12-29T00:00:00Z")
        failure=wave(req,d,None,stamp="2026-12-25T02:00:00Z")
        later=wave(req,ds[0],"Same body",stamp="2026-12-25T03:00:00Z")
        q=dict(req,as_of="2026-12-26T00:00:00Z")
        h=[old,failure,later]
        plan=plan_reuse(q,[d],h)
        self.assertFalse(plan["fresh_urls"])
        self.assertEqual(plan["hits"][0]["lineage"]["original_wave_fingerprint"],_fingerprint(later))
        retry=start(q,h,[d],**OPTS,source_reader=Reader({}))
        out=complete(retry,notes(retry),recheck_by=CUTOFF)
        self.assertFalse(pending(merge_context(out["next_request"],out["waves"]),tid))
        self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})

if __name__=="__main__":unittest.main()
