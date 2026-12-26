"""Exact queued retained-version work; controlled synthetic archives only."""
import unittest
from execution_workbench_cli import dispatch
from execution_workbench_round import start,complete,preview
from execution_workbench_continuation import plan_continuation
from execution_workbench_retention import merge_context
from execution_intelligence import _fingerprint
from test_execution_workbench_simultaneous import wave,pending,CUTOFF
from test_execution_workbench_retained_versions import collect_version
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_cache import later_wave
from test_execution_workbench_round import notes
from test_execution_workbench_counterevidence import OPTS

def worksheet(q,h,limit=36):
    return dispatch(dict(operation="plan_retained_reviews",request=q,waves=h,max_batches=limit))

class ReviewWorksheet(unittest.TestCase):
    def test_empty_archive_still_requires_explicit_valid_opportunity(self):
        req,_=inputs()
        self.assertFalse(worksheet(req,[])["batches"])
        self.assertFalse(worksheet(req,[])["execution_authorized"])
        for invalid in ({},dict(req,origin="SELF_DISCOVERED"),dict(req,as_of="not a time"),
                        dict(req,focus={"unrecognized":{}})):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                worksheet(invalid,[])

    def test_independent_equal_cutoff_urls_pack_without_losing_questions(self):
        from execution_workbench_sources import collect
        req,ds=inputs()
        # Two disjoint URL/association pairs from the same original wave.
        c=collect(req,ds[:2],reader=Reader({A:"Fixture A",B:"Fixture B"}))
        c["captured_at"]="2026-12-25T01:00:00Z"
        c["collection_fingerprint"]=_fingerprint({k:v for k,v in c.items() if k!="collection_fingerprint"})
        h=[dict(request=req,directives=ds[:2],collection=c,notes=[],
                expected_fingerprint=c["collection_fingerprint"],recheck_by=CUTOFF)]
        plan=worksheet(req,h,1)
        self.assertEqual(len(plan["batches"]),1)
        self.assertFalse(plan["deferred_batches"])
        b=plan["batches"][0]
        self.assertEqual(b["review_associations"],2)
        self.assertEqual({x["url"] for x in b["selections"]},{A,B})
        self.assertEqual(b["recheck_by"],CUTOFF)
        col=collect_version(req,b["directives"],h,b["selections"])
        self.assertEqual(col["metrics"]["reader_calls"],0)
        self.assertEqual(len(col["review_items"]),2)
        h.append(later_wave(req,b["directives"],col,cutoff=b["recheck_by"]))
        self.assertFalse(worksheet(req,h)["batches"])
        # Different original cutoffs must stay separate to avoid shortening
        # the validity of a distinct retained original.
        a=wave(req,ds[0],"Fixture A",reviewed=False)
        other=collect(req,[ds[1]],reader=Reader({B:"Fixture B"}))
        other["captured_at"]="2026-12-25T01:00:00Z"
        other["collection_fingerprint"]=_fingerprint({k:v for k,v in other.items() if k!="collection_fingerprint"})
        different=dict(request=req,directives=[ds[1]],collection=other,notes=[],
            expected_fingerprint=other["collection_fingerprint"],recheck_by="2026-12-27T00:00:00Z")
        self.assertEqual(len(worksheet(req,[a,different])["batches"]),2)

    def test_generated_exact_versions_route_and_replan_without_reads(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Original")
        b=wave(req,ds[0],"Second",stamp="2026-12-25T02:00:00Z",cutoff="2026-12-29T00:00:00Z")
        c=wave(req,ds[0],"Third",stamp="2026-12-25T03:00:00Z")
        h=[old,b,c];q=dict(req,as_of="2026-12-26T00:00:00Z")
        plan=worksheet(q,h,1)
        self.assertEqual(len(plan["batches"]),1)
        self.assertEqual(len(plan["deferred_batches"]),1)
        self.assertEqual(plan["fresh_rechecks"],[])
        self.assertFalse(plan["execution_authorized"])
        observed=set()
        for _ in range(2):
            plan=worksheet(q,h,1);batch=plan["batches"][0]
            self.assertEqual(batch["directives"],[d])
            col=collect_version(plan["active_request"],batch["directives"],h,batch["selections"])
            self.assertEqual(col["metrics"]["reader_calls"],0)
            observed.add(col["pages"][0]["text_sha256"])
            h.append(later_wave(plan["active_request"],batch["directives"],col,cutoff=batch["recheck_by"]))
        self.assertEqual(observed,{b["collection"]["pages"][0]["text_sha256"],c["collection"]["pages"][0]["text_sha256"]})
        self.assertFalse(pending(merge_context(q,h),tid))
        self.assertFalse(worksheet(q,h)["batches"])
        self.assertEqual(len(h),5)

    def test_shared_version_groups_distinct_review_associations(self):
        req,ds=inputs()
        h=[wave(req,ds[0],"Shared exact fixture",reviewed=False),
           wave(req,ds[2],"Shared exact fixture",reviewed=False)]
        plan=worksheet(req,h)
        self.assertEqual(len(plan["batches"]),1)
        batch=plan["batches"][0];self.assertEqual(len(batch["directives"]),2)
        col=collect_version(plan["active_request"],batch["directives"],h,batch["selections"])
        self.assertEqual(len(col["review_items"]),2)
        self.assertEqual(col["metrics"]["reader_calls"],0)
        self.assertEqual(len({i["review_id"] for i in col["review_items"]}),2)
        self.assertEqual(len(batch["selections"]),1)

    def test_expiry_failure_and_preview_continuation_hold_exact_pending(self):
        req,ds=inputs();d=ds[2]
        first=start(req,[],[d],**OPTS,source_reader=Reader({A:"Original"}))
        done=complete(first,notes(first),recheck_by=CUTOFF)
        q=dict(done["next_request"],as_of="2026-12-26T00:00:00Z")
        new=wave(q,ds[0],"New version",stamp="2026-12-26T01:00:00Z",cutoff="2026-12-27T00:00:00Z")
        h=done["waves"]+[new]
        p=preview(q,h,[],**OPTS)
        self.assertEqual(len(p["retained_review_plan"]["batches"]),1)
        deferred=preview(q,h,[],**OPTS,defer_associations=[dict(task_id=d["task_id"],alternative=d["alternative"])])
        self.assertFalse(deferred["retained_review_plan"]["batches"])
        self.assertTrue(deferred["retained_review_plan"]["deferred_observations"])
        con=plan_continuation(q,h,first,max_urls_per_association=2,max_unique_urls=2)
        self.assertEqual(con["retained_review_plan"]["batches"],p["retained_review_plan"]["batches"])
        after=dict(q,as_of="2026-12-27T00:00:00Z")
        expired=worksheet(after,h)
        self.assertFalse(expired["batches"]);self.assertTrue(expired["fresh_rechecks"])
        failed=wave(q,d,None,stamp="2026-12-26T02:00:00Z")
        blocked=worksheet(q,h+[failed])
        self.assertFalse(blocked["batches"])
        self.assertTrue(blocked["fresh_rechecks"])
        self.assertTrue(any(x["route"]=="EXACT_VERSION_NOT_ELIGIBLE_FOR_REUSE" for x in blocked["fresh_rechecks"]))

    def test_failed_read_uses_exact_post_failure_cached_original_without_rereading(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Same body",cutoff="2026-12-29T00:00:00Z")
        failure=wave(req,d,None,stamp="2026-12-25T02:00:00Z")
        later=wave(req,ds[0],"Same body",stamp="2026-12-25T03:00:00Z")
        q=dict(req,as_of="2026-12-26T00:00:00Z")
        h=[old,failure,later]
        plan=worksheet(q,h)
        self.assertEqual(len(plan["batches"]),1)
        self.assertFalse(plan["fresh_rechecks"])
        batch=plan["batches"][0]
        self.assertEqual(batch["selections"][0]["original_wave_fingerprint"],_fingerprint(later))
        self.assertEqual(batch["directives"],[d])
        col=collect_version(plan["active_request"],batch["directives"],h,batch["selections"])
        self.assertEqual(col["metrics"]["reader_calls"],0)
        h.append(later_wave(plan["active_request"],batch["directives"],col,cutoff=batch["recheck_by"]))
        self.assertFalse(pending(merge_context(q,h),tid))
        self.assertFalse(worksheet(q,h)["batches"])

    def test_first_review_of_newer_version_does_not_erase_earlier_post_failure_body(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        miss=wave(req,d,None,stamp="2026-12-25T01:00:00Z")
        b=wave(req,ds[0],"Earlier recovered version",stamp="2026-12-25T02:00:00Z")
        c=wave(req,ds[0],"Later recovered version",stamp="2026-12-25T03:00:00Z")
        q=dict(req,as_of="2026-12-26T00:00:00Z");h=[miss,b,c]
        plan=worksheet(q,h)
        self.assertEqual(len([batch for batch in plan["batches"] if batch["directives"]==[d]]),2)
        # Deliberately review the later body first; merge must still expose B.
        batch=next(batch for batch in plan["batches"] if batch["selections"][0]["original_wave_fingerprint"]==_fingerprint(c) and batch["directives"]==[d])
        col=collect_version(plan["active_request"],batch["directives"],h,batch["selections"])
        h.append(later_wave(plan["active_request"],batch["directives"],col,cutoff=batch["recheck_by"]))
        view=merge_context(q,h)
        self.assertEqual({x["text_sha256"] for x in pending(view,tid)},{b["collection"]["pages"][0]["text_sha256"]})
        self.assertEqual(len(worksheet(q,h)["batches"]),1)

if __name__=="__main__":unittest.main()
