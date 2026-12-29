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
