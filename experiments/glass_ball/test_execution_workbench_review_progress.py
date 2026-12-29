"""Synthetic scope evidence only; no automatic source/claim admission."""
import copy
import unittest

from execution_workbench_cli import dispatch
from execution_workbench_sources import collect, plan_review_windows
from test_execution_workbench import request,run
from test_execution_workbench_sources import A,B,Reader,inputs

OPTIONS = dict(max_chars=64, overlap_chars=16)
BODY = "a"*50 + "term xyz" + "b"*64 + "tail exception"


def collection(req=None, ds=None):
    if req is None:
        req, ds = inputs()
    c = collect(req,ds,reader=Reader({A:BODY,B:None}))
    p = plan_review_windows(req,ds,c,expected_fingerprint=c["collection_fingerprint"],
                            **OPTIONS,start_window=0,max_windows=128)
    return req,ds,c,p["windows"]


def record(w,rid,state="NO_RELEVANT_CONTEXT", observations=()):
    return dict(window_index=w["index"],window_id=w["window_id"],review_id=rid,
                disposition=state,reason="Synthetic caller scope assessment",observations=list(observations))


def obs(start,end,classification="SUPPORTS_CONTEXT"):
    return dict(start=start,end=end,quote=BODY[start:end],classification=classification,
                claim="Synthetic scoped observation",decision_effect="Verify decision condition")


def progress(req,ds,c,results,**opts):
    from execution_workbench_sources import reconcile_review_windows
    return reconcile_review_windows(req,ds,c,expected_fingerprint=c["collection_fingerprint"],
                                    results=results,**dict(dict(OPTIONS,max_next_windows=128),**opts))


class ReviewProgressTests(unittest.TestCase):
    def test_directed_priority_benchmark_matches_competent_checklist(self):
        from execution_workbench_window_priority_benchmark import evaluate
        b=evaluate()
        self.assertEqual(b["exact_checklist_parity"],4)
        self.assertEqual(b["totals"]["priority"],b["totals"]["competent_checklist"])
        self.assertEqual(b["totals"]["ordered"]["finished_blocking_window_scopes"],1)
        self.assertEqual(b["totals"]["priority"]["finished_blocking_window_scopes"],3)
        self.assertFalse(b["actual_superiority_proven"])

    def test_partial_recovery_keeps_exact_other_association_in_same_window(self):
        req,ds,c,ws = collection()
        rid,other = ws[0]["review_ids"]
        first = record(ws[0],rid)
        p = progress(req,ds,c,[first],max_next_windows=1)
        self.assertEqual(p["metrics"]["total_associations"],6)
        self.assertEqual(p["metrics"]["recorded_associations"],1)
        self.assertEqual(p["metrics"]["unseen_associations"],5)
        self.assertEqual(p["next_windows"][0]["window_id"],ws[0]["window_id"])
        self.assertEqual(p["next_windows"][0]["pending_review_ids"],[other])
        self.assertEqual(p["missing_reads"],c["missing_reads"])
        self.assertEqual(p["unassigned_pending_tasks"],c["unassigned_pending_tasks"])
        self.assertEqual(p["unreviewed"],c["review_items"])
        self.assertEqual(p["findings"],[])
        self.assertFalse(p["independent_review_authenticated"])
        self.assertFalse(p["execution_authorized"])
        p2=progress(req,ds,c,[first,record(ws[0],other)],max_next_windows=1)
        self.assertEqual(p2["next_windows"][0]["window_id"],ws[1]["window_id"])

    def test_priority_shortest_current_scope_selects_blocking_shared_window_first(self):
        from collections import Counter
        C="https://three.example/terms"
        D="https://four.example/terms"
        for mechanism,buyer,offer in [("Fixture equipment","Operators","Rental"),
                ("Fixture reconciliation","Teams","Reporting"),("Fixture license","Studios","License")]:
            with self.subTest(mechanism=mechanism):
                req=request(mechanism,buyer,offer)
                req["supplemental"]=[dict(key=k,lever="buyer",priority=p,depends_on=[],
                    question="Exact "+k,evidence_needed="Scoped fixture terms",
                    alternatives=[],decision="Check "+k) for k,p in
                    (("later","LATER"),("long","BLOCKING"),("short","BLOCKING"),("shared","MATERIAL"))]
                tasks={t.get("key",t["lever"]):t["task_id"] for t in run(req)["next_tasks"]}
                ds=[dict(task_id=tasks[k],alternative=None,urls=urls) for k,urls in
                    (("later",[A]),("long",[C,D]),("short",[B]),("shared",[B]))]
                c=collect(req,ds,reader=Reader({A:"a"*300,C:"c"*200,D:None,B:"b"*32}))
                ordered=progress(req,ds,c,[],max_next_windows=1)
                p=progress(req,ds,c,[],max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE")
                self.assertEqual(ordered["next_windows"][0]["url"],A)
                self.assertEqual(p["next_windows"][0]["url"],B)
                self.assertEqual(len(p["next_windows"][0]["pending_review_ids"]),2)
                self.assertEqual(p["metrics"],ordered["metrics"])
                self.assertEqual(p["missing_reads"],ordered["missing_reads"])
                self.assertEqual(p["unassigned_pending_tasks"],ordered["unassigned_pending_tasks"])
                self.assertEqual(p["unreviewed"],ordered["unreviewed"])
                self.assertFalse(p["execution_authorized"])
                expected=dispatch(dict(operation="reconcile_review_windows",request=req,directives=ds,
                    collection=c,expected_fingerprint=c["collection_fingerprint"],results=[],
                    **OPTIONS,max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE"))
                self.assertEqual(expected,p)
                w=p["next_windows"][0]
                rs=[record(w,rid) for rid in w["pending_review_ids"]]
                after=progress(req,ds,c,rs,max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE")
                self.assertEqual(after["next_windows"][0]["url"],C)
                self.assertEqual(after["metrics"]["unseen_associations"],p["metrics"]["unseen_associations"]-2)
                self.assertEqual(Counter(x["route"] for x in after["associations"])["READY_FOR_SCOPE_SYNTHESIS"],2)
                # Existing explicitly ordered and omitted defaults stay identical.
                self.assertEqual(ordered,progress(req,ds,c,[],max_next_windows=1,next_policy="ORDERED"))
                with self.assertRaises(ValueError):
                    progress(req,ds,c,[],next_policy="UNDECLARED")

    def test_priority_counts_distinct_task_windows_not_each_url_or_alternative(self):
        C="https://three.example/terms"
        req=request("Fixture batch handoff","Operators","Handoff")
        req["supplemental"]=[dict(key=k,lever="buyer",priority="BLOCKING",depends_on=[],
            question="Verify "+k,evidence_needed="Original fixture",alternatives=["X","Y"] if k=="many" else [],
            decision="Check "+k) for k in ("many","short")]
        tasks={t.get("key",t["lever"]):t["task_id"] for t in run(req)["next_tasks"]}
        ds=[dict(task_id=tasks["short"],alternative=None,urls=[B]),
            dict(task_id=tasks["many"],alternative="X",urls=[A,C]),
            dict(task_id=tasks["many"],alternative="Y",urls=[A,C])]
        c=collect(req,ds,reader=Reader({A:"a"*64,C:"c"*112,B:"b"*64}))
        prior=progress(req,ds,c,[],max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE")
        self.assertEqual(prior["next_windows"][0]["url"],B)
        ws=plan_review_windows(req,ds,c,expected_fingerprint=c["collection_fingerprint"],
                              **OPTIONS,start_window=0,max_windows=128)["windows"]
        rs=[record(w,i) for w in ws if w["url"]==C for i in w["review_ids"]]
        # Now both tasks have one distinct unseen window, but the first can
        # address two separately scoped alternative reviews simultaneously.
        next_=progress(req,ds,c,rs,max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE")
        self.assertEqual(next_["next_windows"][0]["url"],A)
        self.assertEqual(len(next_["next_windows"][0]["pending_review_ids"]),2)
        self.assertEqual(next_["metrics"]["unseen_associations"],3)
        self.assertEqual(next_["observations"],[])

    def test_priority_respects_inherited_current_prerequisites(self):
        req=request("Fixture constrained installation","Operators","Installation")
        req["priority_policy"]="INHERIT_BLOCKING_PREREQUISITES"
        req["supplemental"]=[dict(key="must",lever="offer",priority="BLOCKING",depends_on=["permissions"],
            question="Verify dependent condition",evidence_needed="Original fixture",alternatives=[],decision="Check")]
        tasks={t["lever"]:t for t in run(req)["next_tasks"]}
        self.assertEqual(tasks["permissions"]["priority"],"BLOCKING")
        ds=[dict(task_id=tasks[k]["task_id"],alternative=None,urls=[url])
            for k,url in (("buyer",A),("permissions",B))]
        c=collect(req,ds,reader=Reader({A:"a"*32,B:"b"*112}))
        self.assertEqual(progress(req,ds,c,[],max_next_windows=1)["next_windows"][0]["url"],A)
        p=progress(req,ds,c,[],max_next_windows=1,next_policy="PRIORITY_SHORTEST_SCOPE")
        self.assertEqual(p["next_windows"][0]["url"],B)
        self.assertEqual(p["metrics"]["recorded_associations"],0)
        self.assertFalse(p["source_context_authenticated"])

    def test_context_resolution_keeps_original_hold_and_requires_new_same_scope_context(self):
        from execution_intelligence import _fingerprint
        req,ds,c,ws=collection();rid,other=ws[0]["review_ids"]
        held=record(ws[0],rid,"NEEDS_CONTEXT",[obs(50,58,"PARTIAL")])
        support=record(ws[2],rid,"OBSERVED",[obs(100,108)])
        foreign=record(ws[2],other,"OBSERVED",[obs(100,108)])
        rs=[held,record(ws[1],rid),support,foreign]
        p=progress(req,ds,c,rs)
        self.assertEqual(p["metrics"]["context_hold_associations"],1)
        def oid(r):
            return next(o["observation_id"] for o in p["observations"]
                        if o["review_id"]==r and o["classification"]=="SUPPORTS_CONTEXT")
        resolve=dict(window_index=ws[0]["index"],window_id=ws[0]["window_id"],review_id=rid,
                     expected_result_fingerprint=_fingerprint(held),context_observation_ids=[oid(rid)],
                     reason="Caller explicitly compared distinct later source context")
        q=progress(req,ds,c,rs,context_resolutions=[resolve])
        self.assertEqual(q["results"],p["results"])
        self.assertEqual(q["observations"],p["observations"])
        self.assertEqual(q["context_holds"],[])
        self.assertEqual(q["resolved_context_holds"][0]["original_hold"],p["context_holds"][0])
        self.assertEqual(q["resolved_context_holds"][0]["resolution"],resolve)
        self.assertEqual(q["metrics"]["context_hold_associations"],0)
        self.assertEqual(q["metrics"]["resolved_context_hold_associations"],1)
        self.assertEqual(q["next_windows"],p["next_windows"])
        self.assertFalse(q["independent_review_authenticated"])
        self.assertEqual(q,dispatch(dict(operation="reconcile_review_windows",request=req,directives=ds,
            collection=c,expected_fingerprint=c["collection_fingerprint"],results=rs,
            **OPTIONS,max_next_windows=128,context_resolutions=[resolve])))
        for invalid in ([dict(resolve,context_observation_ids=[oid(other)])],
                        [dict(resolve,expected_result_fingerprint="0"*64)],
                        [dict(resolve,window_id=ws[1]["window_id"])],
                        [dict(resolve,context_observation_ids=[])],[resolve,resolve]):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                progress(req,ds,c,rs,context_resolutions=invalid)
        # Merely reinterpreting an overlapping quote supplies no new context.
        overlap=record(ws[1],rid,"OBSERVED",[obs(50,58)])
        prior=progress(req,ds,c,[held,overlap])
        overlap_id=next(o["observation_id"] for o in prior["observations"] if o["classification"]=="SUPPORTS_CONTEXT")
        with self.assertRaises(ValueError):
            progress(req,ds,c,[held,overlap],context_resolutions=[dict(resolve,context_observation_ids=[overlap_id])])
        # Still-held context cannot bootstrap another resolution.
        with self.assertRaises(ValueError):
            progress(req,ds,c,[held,dict(support,disposition="NEEDS_CONTEXT")],context_resolutions=[resolve])

    def test_one_exact_new_observation_can_explicitly_resolve_two_holds_but_not_other_associations(self):
        from execution_intelligence import _fingerprint
        for mechanism,buyer,offer in (("Fixture rental","Operators","Rent"),("Fixture license","Studios","License"),
                ("Fixture reporting","Teams","Reporting")):
            req=request(mechanism,buyer,offer)
            tasks={t["lever"]:t["task_id"] for t in run(req)["next_tasks"]}
            ds=[dict(task_id=tasks[k],alternative=None,urls=[A]) for k in ("buyer","permissions")]
            req,ds,c,ws=collection(req,ds);rid,other=ws[0]["review_ids"]
            first=record(ws[0],rid,"NEEDS_CONTEXT")
            second=record(ws[1],rid,"OBSERVED",[obs(50,58,"UNKNOWN")])
            other_hold=record(ws[0],other,"NEEDS_CONTEXT")
            tail=record(ws[2],rid,"OBSERVED",[obs(124,132)])
            rs=[first,second,other_hold,tail]
            p=progress(req,ds,c,rs)
            oid=next(o["observation_id"] for o in p["observations"] if o["classification"]=="SUPPORTS_CONTEXT")
            resolutions=[dict(window_index=w["index"],window_id=w["window_id"],review_id=rid,
                expected_result_fingerprint=_fingerprint(r),context_observation_ids=[oid],
                reason="Explicit original additional context") for w,r in ((ws[0],first),(ws[1],second))]
            q=progress(req,ds,c,rs,context_resolutions=resolutions,next_policy="PRIORITY_SHORTEST_SCOPE")
            self.assertEqual(q,progress(req,ds,c,list(reversed(rs)),context_resolutions=list(reversed(resolutions)),
                                        next_policy="PRIORITY_SHORTEST_SCOPE"))
            self.assertEqual(q["metrics"]["context_hold_associations"],1)
            self.assertEqual(q["metrics"]["resolved_context_hold_associations"],2)
            self.assertEqual(q["context_holds"][0]["review_id"],other)
            self.assertEqual(q["results"],p["results"])
            self.assertEqual(q["observations"],p["observations"])
            self.assertEqual(next(x["route"] for x in q["associations"] if x["review_id"]==rid),"READY_FOR_SCOPE_SYNTHESIS")
            self.assertEqual(q["metrics"]["unseen_associations"],p["metrics"]["unseen_associations"])
            self.assertFalse(q["execution_authorized"])

    def test_overlap_duplicate_exact_coordinates_and_distinct_contradiction(self):
        req,ds,c,ws=collection()
        rid,other=ws[0]["review_ids"]
        shared=[obs(50,58)]
        rs=[record(ws[0],rid,"OBSERVED",shared),record(ws[1],rid,"OBSERVED",shared),
            record(ws[2],rid),
            record(ws[0],other,"OBSERVED",[obs(50,58,"CONTRADICTS")]),
            record(ws[1],other,"OBSERVED",[obs(50,58)]),record(ws[2],other)]
        p=progress(req,ds,c,rs)
        self.assertEqual(p["metrics"]["total_associations"],6)
        self.assertEqual(p["metrics"]["unique_observations"],3)
        self.assertEqual(p["metrics"]["avoided_duplicate_observations"],1)
        found=[o for o in p["observations"] if o["review_id"]==rid]
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["window_ids"],[ws[0]["window_id"],ws[1]["window_id"]])
        statuses={r["review_id"]:r["route"] for r in p["associations"]}
        self.assertEqual(statuses[rid],"READY_FOR_SCOPE_SYNTHESIS")
        self.assertEqual(statuses[other],"CONTRARY_CONTEXT_CHALLENGE")
        self.assertEqual(p["next_windows"],[])
        self.assertEqual(p["findings"],[])
        self.assertEqual(len(p["unreviewed"]),2)

    def test_unknown_and_partial_hold_not_rescheduled_as_unseen(self):
        req,ds,c,ws=collection()
        rid,other=ws[0]["review_ids"]
        records=[record(w,i) for w in ws for i in w["review_ids"]]
        records[0]=record(ws[0],rid,"NEEDS_CONTEXT",[obs(50,58,"PARTIAL")])
        records[1]=record(ws[0],other,"OBSERVED",[obs(50,58,"UNKNOWN")])
        p=progress(req,ds,c,records)
        self.assertEqual(p["metrics"]["unseen_associations"],0)
        self.assertEqual(p["metrics"]["context_hold_associations"],2)
        self.assertEqual(p["next_windows"],[])
        self.assertEqual(len(p["context_holds"]),2)
        self.assertTrue(all(r["route"]=="RESOLVE_CONTEXT_HOLDS" for r in p["associations"]))
        self.assertEqual(len(p["observations"]),2)

    def test_exact_scope_bounds_invalid_duplicate_and_stale(self):
        req,ds,c,ws=collection()
        rid=ws[0]["review_ids"][0]
        first=record(ws[0],rid)
        bad=[dict(first,window_id=ws[1]["window_id"]),dict(first,review_id="unknown"),
             dict(first,window_index=True),dict(first,disposition="OBSERVED"),
             dict(first,observations=[obs(50,58)]),
             record(ws[0],rid,"OBSERVED",[obs(100,105)]),
             record(ws[0],rid,"OBSERVED",[dict(obs(50,58),quote="wrong")]),
             record(ws[0],rid,"OBSERVED",[dict(obs(50,58),start=True)])]
        for b in bad:
            with self.subTest(b=b),self.assertRaises(ValueError):
                progress(req,ds,c,[b])
        with self.assertRaises(ValueError):
            progress(req,ds,c,[first,dict(first,reason="different")])
        p=progress(req,ds,c,[first,copy.deepcopy(first)])
        self.assertEqual(p["metrics"]["recorded_associations"],1)
        self.assertEqual(p["metrics"]["duplicate_results"],1)
        changed=copy.deepcopy(c);changed["pages"][0]["text"]="changed"
        with self.assertRaises(ValueError):
            progress(req,ds,changed,[first])

    def test_cli_and_mutation_isolation_and_order_independence(self):
        req,ds,c,ws=collection()
        rid=ws[0]["review_ids"][0]
        rs=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid,"OBSERVED",[obs(50,58)])]
        before=copy.deepcopy((req,ds,c,rs))
        p=progress(req,ds,c,rs)
        self.assertEqual(p,progress(req,ds,c,list(reversed(rs))))
        q=dispatch(dict(operation="reconcile_review_windows",request=req,directives=ds,collection=c,
                        expected_fingerprint=c["collection_fingerprint"],results=rs,
                        **OPTIONS,max_next_windows=128))
        self.assertEqual(p,q)
        p["results"][0]["observations"].clear()
        p["next_windows"][0]["review_ids"].clear()
        self.assertEqual((req,ds,c,rs),before)

    def test_progress_rejects_unfinishable_layout_before_any_work(self):
        req=request();t=run(req)["next_tasks"][0]
        ds=[dict(task_id=t["task_id"],alternative=None,urls=[A])]
        for count in (8192,8193):
            c=collect(req,ds,reader=Reader({A:"x"*(32*count)}))
            opts=dict(max_chars=32,overlap_chars=0,max_next_windows=1)
            if count==8193:
                with self.assertRaisesRegex(ValueError,"larger windows or smaller scope"):
                    progress(req,ds,c,[],**opts)
            else:
                p=progress(req,ds,c,[],**opts)
                self.assertEqual(p["metrics"]["total_associations"],8192)
                self.assertEqual(len(p["next_windows"]),1)

    def test_retained_progress_across_distinct_mechanisms_no_duplicate_review_requests(self):
        for mechanism,buyer,offer in (("Fixture rental","Contractors","Equipment"),
            ("Fixture reconciliation","Firms","Subscription"),
            ("Fixture licensing","Studios","Rights")):
            with self.subTest(mechanism=mechanism):
                req=request(mechanism,buyer,offer)
                ds=[dict(task_id=t["task_id"],alternative=None,urls=[A]) for t in run(req)["next_tasks"]]
                req,ds,c,ws=collection(req,ds)
                prior=[record(w,rid) for w in ws[:2] for rid in w["review_ids"]]
                p=progress(req,ds,c,prior)
                self.assertEqual(p["metrics"]["total_associations"],9)
                self.assertEqual(p["metrics"]["recorded_associations"],6)
                self.assertEqual(sum(len(w["pending_review_ids"]) for w in p["next_windows"]),3)
                self.assertEqual(len(p["next_windows"]),1)
                self.assertEqual(p["next_windows"][0]["index"],2)
                # Competent caller retaining exact progress schedules the same
                # three outstanding associations, versus nine on full replay.
                remaining={(w["index"],i) for w in ws for i in w["review_ids"]} - {
                    (r["window_index"],r["review_id"]) for r in prior}
                self.assertEqual(remaining,{(w["index"],i) for w in p["next_windows"] for i in w["pending_review_ids"]})
