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
    def test_preview_to_exact_round_without_manual_reassembly(self):
        req,ds=inputs();d=ds[2]
        h=[wave(req,d,"Original"),wave(req,ds[0],"Changed",stamp="2026-12-25T02:00:00Z")]
        q=dict(req,as_of="2026-12-26T00:00:00Z")
        plan=preview(q,h,[],**OPTS)["retained_review_plan"]
        b=plan["batches"][0]
        env=dict(operation="start_retained_review_round",request=q,waves=h,worksheet=plan,
                 batch_fingerprint=b["batch_fingerprint"])
        r=dispatch(env)
        self.assertEqual(r["phase"],"EXACT_RETAINED_REVIEW")
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        self.assertEqual(r["directives"],b["directives"])
        self.assertEqual(r["prior_waves"],h)
        self.assertFalse(r["execution_authorized"])
        out=dispatch(dict(operation="complete_round",round=r,notes=notes(r),recheck_by=None))
        self.assertEqual(out["waves"][:len(h)],h)
        self.assertEqual(out["waves"][-1]["recheck_by"],b["recheck_by"])
        self.assertFalse(pending(out,d["task_id"]))
        self.assertFalse(out["execution_authorized"])
        self.assertFalse(plan_continuation(out["next_request"],out["waves"],r,
            max_urls_per_association=2,max_unique_urls=2).get("retained_review_plan",{}).get("batches"))
        import copy
        forged=copy.deepcopy(plan)
        forged["batches"][0]["recheck_by"]="2028-01-01T00:00:00Z"
        forged["worksheet_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="worksheet_fingerprint"})
        for bad in (dict(env,worksheet=forged),dict(env,waves=out["waves"]),
                    dict(env,batch_fingerprint="0"*64),dict(env,request=dict(q,as_of="2026-12-27T00:00:00Z"))):
            with self.subTest(kind=str(bad.keys())),self.assertRaises(ValueError):
                dispatch(bad)

    def test_retained_round_preserves_explicit_deferrals_and_other_versions(self):
        req,ds=inputs();buyer=ds[2];owner=ds[0]
        h=[wave(req,buyer,"Original",reviewed=False),wave(req,owner,"Original",reviewed=False),
           wave(req,owner,"Changed",stamp="2026-12-25T02:00:00Z",reviewed=False)]
        q=dict(req,as_of="2026-12-26T00:00:00Z")
        plan=preview(q,h,[],**OPTS,defer_associations=[dict(task_id=buyer["task_id"],alternative=None)])["retained_review_plan"]
        r=dispatch(dict(operation="start_retained_review_round",request=q,waves=h,worksheet=plan,
            batch_fingerprint=plan["batches"][0]["batch_fingerprint"]))
        self.assertTrue(r["unresolved"])
        self.assertNotIn(buyer["task_id"],{x["task_id"] for x in r["collection"]["review_items"]})
        out=complete(r,notes(r),recheck_by=None)
        con=plan_continuation(out["next_request"],out["waves"],r,max_urls_per_association=2,max_unique_urls=2)
        self.assertTrue(con["retained_review_plan"]["deferred_observations"])
        self.assertTrue(con["retained_review_plan"]["batches"])
        self.assertTrue(pending(out,buyer["task_id"]))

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

    def test_continuation_prefers_available_original_to_redundant_retry(self):
        req,ds=inputs();d=ds[2]
        first=start(req,[],[d],**OPTS,source_reader=Reader({A:None}))
        done=complete(first,[],recheck_by=CUTOFF)
        first_wave=done["waves"][0]
        # Both capture times are explicit fixtures; later source capture
        # follows failure by logical request clock.
        later_q=dict(req,as_of="2026-12-26T00:00:00Z")
        later=wave(later_q,ds[0],"Recovered fixture",stamp="2026-12-26T01:00:00Z")
        h=[first_wave,later];q=dict(req,as_of="2026-12-26T02:00:00Z")
        c=plan_continuation(q,h,first,max_urls_per_association=2,max_unique_urls=2,retry_failed=True)
        self.assertTrue(c["retained_review_plan"]["batches"])
        self.assertFalse(c["directives"])
        self.assertEqual(c["leads"][0]["status"],"BODY_CAPTURED_REVIEW_REQUIRED")
        r=dispatch(dict(operation="start_retained_review_round",request=q,waves=h,
             worksheet=c["retained_review_plan"],batch_fingerprint=c["retained_review_plan"]["batches"][0]["batch_fingerprint"]))
        self.assertEqual(r["collection"]["metrics"]["reader_calls"],0)
        done=complete(r,notes(r),recheck_by=None)
        self.assertFalse(pending(done,d["task_id"]))

    def test_direct_lead_retained_first_preserves_novel_and_expired_work(self):
        req,ds=inputs();d=ds[2];q=dict(req,as_of="2026-12-26T00:00:00Z")
        h=[wave(req,d,None,stamp="2026-12-25T01:00:00Z"),
           wave(req,ds[0],"Earlier recovered",stamp="2026-12-25T02:00:00Z"),
           wave(req,ds[0],"Later recovered",stamp="2026-12-25T03:00:00Z")]
        opts=dict(OPTS,max_queries=2)
        p=preview(q,h,[d],**opts)
        self.assertEqual(p["phase"],"RETAINED_REVIEW_PENDING")
        self.assertEqual(p["fresh_source_urls"],[])
        self.assertFalse(p["search_phrases"])
        self.assertEqual(len(p["retained_review_plan"]["batches"]),2)
        r=start(q,h,[d],**opts)
        self.assertIsNone(r["collection"])
        self.assertEqual(r["retained_review_plan"],p["retained_review_plan"])
        c=plan_continuation(q,h,r,max_urls_per_association=2,max_unique_urls=2,retry_failed=True)
        self.assertFalse(c["directives"])
        self.assertEqual(c["leads"][0]["status"],"BODY_CAPTURED_REVIEW_REQUIRED")
        self.assertFalse(r["execution_authorized"])
        # A novel URL remains eligible; the old exact originals are still
        # independently adjudicated, including any contradictory note.
        mixed=dict(d,urls=[A,B]);reader=Reader({B:"Novel fixture"})
        r=start(q,h,[mixed],**opts,source_reader=reader)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(r["directives"],[dict(d,urls=[B])])
        self.assertEqual(len(r["retained_review_plan"]["batches"]),2)
        # A newer expired competing original requires a genuine recheck,
        # not resurrection of an older retained original.
        expired=wave(req,ds[0],"Later recovered",stamp="2026-12-25T03:00:00Z",
                     cutoff="2026-12-26T00:00:00Z")
        mixed_history=[wave(req,d,"Original"),h[1],expired]
        p=preview(q,mixed_history,[d],**opts)
        self.assertEqual(p["fresh_source_urls"],[A])
        self.assertFalse(p["retained_review_plan"]["batches"])
        self.assertTrue(p["retained_review_plan"]["fresh_rechecks"])
        # Reviewing one of two eligible originals cannot discard the other
        # one even when the first exact note is contradictory.
        p=preview(q,h,[d],**opts);b=p["retained_review_plan"]["batches"][0]
        r=dispatch(dict(operation="start_retained_review_round",request=q,waves=h,
                        worksheet=p["retained_review_plan"],batch_fingerprint=b["batch_fingerprint"]))
        n=notes(r);n[0]["classification"]="CONTRADICTS"
        done=complete(r,n,recheck_by=None)
        after=preview(done["next_request"],done["waves"],[d],**OPTS)
        self.assertFalse(after["fresh_source_urls"])
        self.assertEqual(len(after["retained_review_plan"]["batches"]),1)
        self.assertFalse(after["execution_authorized"])
        self.assertEqual(done["waves"][:len(h)],h)

    def test_search_receipt_selected_retained_lead_keeps_exact_route_lineage(self):
        from execution_workbench_queries import search
        from test_execution_workbench_queries import Search
        from execution_workbench_round import ResearchRoundSession
        req,ds=inputs();d=ds[0];q=dict(req,as_of="2026-12-26T00:00:00Z")
        h=[wave(req,d,"Original"),wave(req,ds[2],"Changed",stamp="2026-12-25T02:00:00Z")]
        current=merge_context(q,h)["workbench"];key=(d["task_id"],d["alternative"])
        deferrals=[dict(task_id=t["task_id"],alternative=a) for t in current["next_tasks"]
                   for a in t["alternatives"] or [None] if (t["task_id"],a)!=key]
        anchor=dict(task_id=key[0],alternative=key[1],scope_anchor=req["scope"]["business"],
                    alternative_anchor=key[1],intent="operator access")
        opts=dict(OPTS,max_queries=1,anchors=[anchor],defer_associations=deferrals)
        p=preview(q,h,[],**opts)
        receipt=search(p["active_request"],p["query_plan"],reader=Search([dict(kind="web",url=A)]))
        after=preview(q,h,[],**opts,search_result=receipt)
        self.assertEqual(after["fresh_source_urls"],[])
        self.assertEqual(after["directives"],[])
        self.assertEqual(after["lead_routing"]["directives"],[d])
        session=ResearchRoundSession(q,h,[],**opts)
        session.attach_search_result(receipt)
        self.assertEqual(session.preview(),after)
        r=session.collect()
        self.assertIsNone(r["collection"])
        self.assertEqual(r["search_result"],receipt)
        import copy
        forged=copy.deepcopy(r)
        for row in forged["unresolved"]:
            if row["reason"]=="SEARCH_RETAINED_REVIEW_REQUIRED":row["urls"]=[B]
        forged["round_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="round_fingerprint"})
        with self.assertRaises(ValueError):
            plan_continuation(q,h,forged,max_urls_per_association=2,max_unique_urls=2)
        c=plan_continuation(q,h,r,max_urls_per_association=2,max_unique_urls=2,retry_failed=True)
        self.assertEqual(c["leads"][0]["status"],"BODY_CAPTURED_REVIEW_REQUIRED")
        self.assertFalse(c["directives"])
        mixed=search(p["active_request"],p["query_plan"],reader=Search([dict(kind="web",url=A),dict(kind="web",url=B)]))
        reader=Reader({B:"Newly supplied lead"})
        r=start(q,h,[],**opts,search_result=mixed,source_reader=reader)
        self.assertEqual(reader.reads,[B])
        self.assertEqual(r["directives"],[dict(d,urls=[B])])
        self.assertEqual(r["lead_routing"]["directives"],[dict(d,urls=[A,B])])
        done=complete(r,notes(r),recheck_by=CUTOFF)
        c=plan_continuation(done["next_request"],done["waves"],r,max_urls_per_association=2,max_unique_urls=2)
        self.assertTrue(c["retained_review_plan"]["batches"])
        self.assertFalse(c["directives"])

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
