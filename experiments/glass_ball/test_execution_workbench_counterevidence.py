"""Controlled exact-source fixture: novel direct context must not be buried."""
import unittest
from execution_workbench_round import start,complete,preview
from execution_workbench import build
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import notes

OPTS=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=2,anchors=[],
          lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=2)
CUTOFF="2027-01-01T00:00:00Z"
class ExplicitEvidence(unittest.TestCase):
    def test_new_explicit_counterevidence_routes_without_repeating_reviewed_association(self):
        req,ds=inputs();d=ds[2];tid=d['task_id']
        first=start(req,[],[d],**OPTS,source_reader=Reader({A:'Controlled supporting context'}))
        old=complete(first,notes(first),recheck_by=CUTOFF)
        current=old['next_request'];waves=old['waves']
        self.assertEqual(next(t for t in build(current)['tasks'] if t['task_id']==tid)['route'],
                         'INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW')
        duplicate=preview(current,waves,[d],**OPTS)
        self.assertEqual(duplicate['fresh_source_urls'],[])
        d2=dict(d,urls=[A,B]);r=Reader({B:'Controlled counter context'})
        second=start(current,waves,[d2],**OPTS,source_reader=r)
        self.assertEqual(r.reads,[B])
        self.assertEqual(second['directives'],[dict(d,urls=[B])])
        reviewed=notes(second);reviewed[0]['classification']='CONTRADICTS'
        out=complete(second,reviewed,recheck_by=CUTOFF)
        self.assertEqual(next(t for t in out['workbench']['tasks'] if t['task_id']==tid)['route'],'RESOLVE_CONFLICT')
        self.assertEqual(len(out['waves']),2)
        self.assertFalse(out['execution_authorized'])
        self.assertFalse(out['independent_review_authenticated'])
    def test_successful_exact_retry_suppresses_review_not_history(self):
        req,ds=inputs();d=ds[2]
        missed=start(req,[],[d],**OPTS,source_reader=Reader({A:None}))
        self.assertEqual(len(missed["collection"]["missing_reads"]),1)
        one=complete(missed,[],recheck_by=CUTOFF)
        attempted=start(one["next_request"],one["waves"],[d],**OPTS,source_reader=Reader({A:"Fixture recovered body"}))
        self.assertEqual(len(attempted["collection"]["review_items"]),1)
        two=complete(attempted,notes(attempted),recheck_by=CUTOFF)
        again=start(two["next_request"],two["waves"],[d],**OPTS,source_reader=Reader({}))
        self.assertIsNone(again["collection"])
        self.assertTrue(any(x.get("reason")=="EXACT_ACTIVE_ASSOCIATION_ALREADY_REVIEWED" for x in again["unresolved"]))
        self.assertEqual(len(two["waves"]),2)
        self.assertEqual(two["waves"][0],one["waves"][0])
        self.assertFalse(again["execution_authorized"])
    def test_only_same_reviewed_body_clears_unreviewed_history(self):
        req,ds=inputs();d=ds[2]
        first=start(req,[],[d],**OPTS,source_reader=Reader({A:"Fixture unreviewed body"}))
        one=complete(first,[],recheck_by=CUTOFF)
        second=start(one["next_request"],one["waves"],[d],**OPTS,source_reader=Reader({}))
        two=complete(second,notes(second),recheck_by=CUTOFF)
        again=start(two["next_request"],two["waves"],[d],**OPTS,source_reader=Reader({}))
        self.assertIsNone(again["collection"])
        self.assertEqual(two["waves"][0],one["waves"][0])

    def test_different_body_or_later_failure_not_suppressed(self):
        from execution_workbench_round import _active_reviewed_links
        row=dict(task_id="fixture_task",alternative=None,url=A,text_sha256="a"*64)
        good=dict(row,classification="SUPPORTS_CONTEXT")
        def w(reviewed=(),missing=(),unreviewed=()):
            return dict(status="ACTIVE",review=dict(reviewed=list(reviewed),missing_reads=list(missing),unreviewed=list(unreviewed)))
        key=(row["task_id"],None,A)
        self.assertEqual(_active_reviewed_links({"history":[w(missing=[row]),w(reviewed=[good])]}),{key})
        self.assertEqual(_active_reviewed_links({"history":[w(reviewed=[good]),w(missing=[row])]}),set())
        self.assertEqual(_active_reviewed_links({"history":[w(unreviewed=[dict(row,text_sha256="b"*64)]),w(reviewed=[good])]}),set())
        self.assertEqual(_active_reviewed_links({"history":[w(reviewed=[dict(good,classification="CONTRADICTS")]),w(reviewed=[good])]}),set())
    def test_cross_task_changed_body_requires_exact_review_even_ready(self):
        from execution_workbench_sources import collect
        def captured(req,d,body):
            c=collect(req,[d],reader=Reader({A:body}))
            return dict(request=req,directives=[d],collection=c,notes=notes(dict(collection=c)),
                        expected_fingerprint=c["collection_fingerprint"],recheck_by=CUTOFF)
        req,ds=inputs();d=ds[2]
        first=captured(req,d,"Original buyer body")
        changed=captured(req,ds[0],"Changed source body")
        for opts in (OPTS,{k:v for k,v in OPTS.items() if k not in ("lead_policy","max_fresh_reads")}):
            r=Reader({A:"Current source body"})
            actual=start(req,[first,changed],[d],**opts,source_reader=r)
            self.assertEqual(r.reads,[])
            self.assertIsNone(actual["collection"])
            self.assertEqual(actual["phase"],"RETAINED_REVIEW_PENDING")
            from execution_workbench_round import start_retained_review_round
            plan=actual["retained_review_plan"]
            exact=start_retained_review_round(req,[first,changed],plan,plan["batches"][0]["batch_fingerprint"])
            self.assertEqual(len(exact["collection"]["review_items"]),1)
            self.assertEqual(exact["collection"]["pages"][0]["text"],"Changed source body")
            self.assertEqual(exact["collection"]["metrics"]["reader_calls"],0)
            self.assertFalse(actual["execution_authorized"])

    def test_reordered_history_cannot_hide_later_failure(self):
        from execution_workbench_sources import collect
        req,ds=inputs();d=ds[2];later=dict(req,as_of="2026-12-26T00:00:00Z")
        def captured(q,body):
            c=collect(q,[d],reader=Reader({A:body}))
            return dict(request=q,directives=[d],collection=c,notes=notes(dict(collection=c)),
                        expected_fingerprint=c["collection_fingerprint"],recheck_by=CUTOFF)
        old=captured(req,"Supporting body")
        late=captured(later,None)
        from execution_workbench_retention import merge_context
        for waves in ([old,late],[late,old]):
            projection=merge_context(later,waves)
            pending=[x for x in projection["unresolved"] if x["task_id"]==d["task_id"]]
            self.assertEqual(len(pending),1)
            self.assertEqual(len(pending[0]["pending"]),1)
            self.assertIn(d["task_id"],{t["task_id"] for t in projection["workbench"]["next_tasks"]})
            self.assertFalse(projection["execution_authorized"])
            reader=Reader({A:"Fresh recovered fixture"})
            out=start(later,waves,[d],**OPTS,source_reader=reader)
            self.assertEqual(reader.reads,[A])
            self.assertEqual(out["directives"],[d])
            self.assertEqual(len(out["collection"]["review_items"]),1)
            self.assertFalse(out["execution_authorized"])
        # A previously returned ready finding is preserved but must no
        # longer silently determine the current readiness projection.
        ready=merge_context(req,[old])["next_request"]
        carried=merge_context(dict(ready,as_of=later["as_of"]),[late,old])
        self.assertEqual(carried["findings"][0]["status"],"UNRESOLVED")
        self.assertEqual(next(t for t in carried["workbench"]["tasks"] if t["task_id"]==d["task_id"])["route"],"RESOLVE_CONFLICT")
        recovered_req=dict(later,as_of="2026-12-27T00:00:00Z")
        recovered=captured(recovered_req,"Recovered reviewed body")
        replay=merge_context(recovered_req,[late,recovered,old])
        self.assertFalse(any(x["task_id"]==d["task_id"] for x in replay["unresolved"]))
        self.assertIn(d["task_id"],{t["task_id"] for t in replay["workbench"]["review_queue"]})
        self.assertEqual(len(replay["history"]),3)
    def test_carried_pending_only_hold_retired_after_exact_review(self):
        from execution_workbench_retention import merge_context
        from execution_workbench_sources import collect
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        def capture(q,body,classification="SUPPORTS_CONTEXT",reviewed=True):
            c=collect(q,[d],reader=Reader({A:body}))
            n=notes(dict(collection=c)) if reviewed else []
            for row in n:row["classification"]=classification
            return dict(request=q,directives=[d],collection=c,notes=n,
                        expected_fingerprint=c["collection_fingerprint"],recheck_by=CUTOFF)
        old=capture(req,"Supporting body")
        q2=dict(merge_context(req,[old])["next_request"],as_of="2026-12-26T00:00:00Z")
        fail=capture(q2,None)
        blocked=merge_context(q2,[old,fail])
        q3=dict(blocked["next_request"],as_of="2026-12-27T00:00:00Z")
        hold=blocked["findings"][0]
        self.assertEqual(hold["status"],"UNRESOLVED")
        good=capture(q3,"Recovered body")
        for waves in ([old,fail,good],[good,fail,old]):
            out=merge_context(q3,waves)
            self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})
            self.assertNotIn(hold,out["next_request"]["findings"])
            self.assertEqual(out["resolved_pending_holds"][0]["finding"],hold)
            self.assertEqual(good["request"]["findings"],q3["findings"])
            self.assertIn(hold,good["request"]["findings"])
            self.assertFalse(out["execution_authorized"])
            self.assertFalse(out["independent_review_authenticated"])
            self.assertIn(tid,{t["task_id"] for t in build(out["next_request"])["review_queue"]})
            # New unrelated lead still goes through exact packet preparation/review.
            attempt=start(out["next_request"],waves,[dict(d,urls=[B])],**OPTS,source_reader=Reader({B:"New exact source"}))
            completed=complete(attempt,notes(attempt),recheck_by=CUTOFF)
            self.assertFalse(completed["execution_authorized"])
        # A genuine independent hold is not retired by identical source recovery.
        manual=dict(hold,summary="Unresolved independent receipt scope")
        q4=dict(q3,findings=[*q3["findings"],manual])
        held=merge_context(q4,[old,fail,good])
        self.assertIn(manual,held["next_request"]["findings"])
        self.assertIn(tid,{t["task_id"] for t in held["workbench"]["next_tasks"]})
        forged=dict(hold,source_ids=["f"*64])
        forged_req=dict(q3,findings=[f if f!=hold else forged for f in q3["findings"]])
        forged_wave=capture(forged_req,"Recovered body")
        held=merge_context(forged_req,[old,fail,forged_wave])
        self.assertIn(forged,held["next_request"]["findings"])
        self.assertNotIn("resolved_pending_holds",held)
        # A later review without the carried finding's original archived
        # request is not permission to remove the only copy of the hold.
        no_copy=capture(dict(q3,findings=q2["findings"]),"Recovered body")
        held=merge_context(q3,[old,fail,no_copy])
        self.assertIn(hold,held["next_request"]["findings"])
        # New failures must still re-open a previously recovered ready task.
        clean=merge_context(q3,[old,fail,good])
        q4=dict(clean["next_request"],as_of="2026-12-28T00:00:00Z")
        newer=capture(q4,None)
        held=merge_context(q4,[old,fail,good,newer])
        self.assertIn(tid,{t["task_id"] for t in held["workbench"]["next_tasks"]})
        self.assertTrue(any(x["task_id"]==tid and x["pending"] for x in held["unresolved"]))
        for bad in (capture(q3,"Recovered body","PARTIAL"),
                    capture(q3,"Recovered body","CONTRADICTS"),
                    capture(q3,"Recovered body","UNKNOWN"),
                    capture(q3,"Recovered body",reviewed=False)):
            held=merge_context(q3,[old,fail,bad])
            self.assertIn(hold,held["next_request"]["findings"])
            self.assertIn(tid,{t["task_id"] for t in held["workbench"]["next_tasks"]})
    def test_carried_unreviewed_hold_requires_same_body(self):
        from execution_workbench_retention import merge_context
        from execution_workbench_sources import collect
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        def capture(q,body,reviewed=True):
            c=collect(q,[d],reader=Reader({A:body}))
            return dict(request=q,directives=[d],collection=c,
                        notes=notes(dict(collection=c)) if reviewed else [],
                        expected_fingerprint=c["collection_fingerprint"],recheck_by=CUTOFF)
        old=capture(req,"Original reviewed body")
        q2=dict(merge_context(req,[old])["next_request"],as_of="2026-12-26T00:00:00Z")
        unread=capture(q2,"New unreviewed body",False)
        blocked=merge_context(q2,[old,unread])
        hold=blocked["findings"][0]
        q3=dict(blocked["next_request"],as_of="2026-12-27T00:00:00Z")
        wrong=capture(q3,"Different reviewed body")
        held=merge_context(q3,[old,unread,wrong])
        self.assertIn(hold,held["next_request"]["findings"])
        self.assertNotIn("resolved_pending_holds",held)
        exact=capture(q3,"New unreviewed body")
        out=merge_context(q3,[old,unread,exact])
        self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})
        self.assertEqual(out["resolved_pending_holds"][0]["finding"],hold)
        self.assertIn(hold,exact["request"]["findings"])
if __name__=='__main__':unittest.main()
