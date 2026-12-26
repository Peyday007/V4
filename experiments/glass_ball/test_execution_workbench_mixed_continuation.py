"""Retained-first decision routing across synthetic scopes, no live research."""
import unittest
from execution_workbench import build
from execution_workbench_continuation import (
    prepare_continuation_round, prepare_multi_continuation_round,
    start_continuation_round, start_multi_continuation_round,
)
from execution_workbench_round import start, complete, start_retained_review_round
from test_execution_workbench import request
from test_execution_workbench_sources import inputs, Reader, A, B
from test_execution_workbench_round import OPTIONS, notes

C="https://fixture.example/extra"
D="https://fixture.example/other"
CUTOFF="2027-01-01T00:00:00Z"
OPTS=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
DIRECT=dict(OPTIONS,max_queries=0)

def make(req, directives, pages, **kw):
    return start(req,[],directives,**dict(DIRECT,**kw),source_reader=Reader(pages))

def finish_retained(req,waves,p,classification="SUPPORTS_CONTEXT"):
    worksheet=p["continuation"]["retained_review_plan"]
    r=start_retained_review_round(req,waves,worksheet,worksheet["batches"][0]["batch_fingerprint"])
    return complete(r,[dict(n,classification=classification) for n in notes(r)])

class MixedContinuation(unittest.TestCase):
    def test_same_association_retained_review_prevents_one_unneeded_read(self):
        req,ds=inputs();d=dict(ds[2],urls=[A,C])
        r=make(req,[d],{A:"Fixture source context"})
        done=complete(r,[],recheck_by=CUTOFF);current,waves=done["next_request"],done["waves"]
        p=prepare_continuation_round(current,waves,r,**OPTS)
        self.assertEqual(p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[])
        self.assertEqual(next(x for x in p["continuation"]["leads"] if x["url"]==C)["status"],
                         "DEFERRED_PENDING_EXACT_RETAINED_REVIEW")
        self.assertEqual(len(p["continuation"]["leads"]),2)
        reader=Reader({C:"Must not read"})
        with self.assertRaises(ValueError):
            start_continuation_round(current,waves,r,**OPTS,expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[])
        end=finish_retained(current,waves,p)
        after=prepare_continuation_round(end["next_request"],end["waves"],r,**OPTS)
        self.assertEqual(after["round_preview"]["fresh_source_urls"],[])
        self.assertTrue(any(x["url"]==C for x in after["continuation"]["leads"]))
        self.assertEqual(end["waves"][-1]["recheck_by"],CUTOFF)
        self.assertFalse(end["execution_authorized"])

    def test_partial_retained_review_releases_novel_lead(self):
        req,ds=inputs();r=make(req,[dict(ds[2],urls=[A,C])],{A:"Fixture partial"})
        done=complete(r,[],recheck_by=CUTOFF)
        p=prepare_continuation_round(done["next_request"],done["waves"],r,**OPTS)
        end=finish_retained(done["next_request"],done["waves"],p,"PARTIAL")
        after=prepare_continuation_round(end["next_request"],end["waves"],r,**OPTS)
        self.assertEqual(after["round_preview"]["fresh_source_urls"],[C])

    def test_independent_same_tier_and_competing_alternative_not_suppressed(self):
        req,ds=inputs();r=make(req,[dict(ds[0],urls=[A,C]),ds[1]],{A:"Fixture partial option"},max_unique_urls=1)
        done=complete(r,[],recheck_by=CUTOFF)
        p=prepare_continuation_round(done["next_request"],done["waves"],r,**OPTS)
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
        self.assertEqual(next(x for x in p["continuation"]["leads"] if x["url"]==C)["status"],
                         "DEFERRED_PENDING_EXACT_RETAINED_REVIEW")
        self.assertTrue(p["continuation"]["retained_review_plan"]["batches"])

    def test_blocking_retained_precedes_lower_priority_but_keeps_other_pivots(self):
        req=request();req["supplemental"]=[
            dict(key="gate",lever="permissions",priority="BLOCKING",depends_on=[],question="Fixture access?",
                 alternatives=[],decision="Resolve exact gate",evidence_needed="Primary fixture document"),
            dict(key="later",lever="buyer",priority="LATER",depends_on=[],question="Fixture later?",
                 alternatives=[],decision="Research later",evidence_needed="Primary fixture data"),
            dict(key="dependent",lever="buyer",priority="MATERIAL",depends_on=["gate"],question="Fixture dependent?",
                 alternatives=[],decision="Check after gate",evidence_needed="Primary fixture data")]
        tasks={t.get("key",t["lever"]):t["task_id"] for t in build(req)["tasks"]}
        d=lambda k,u:dict(task_id=tasks[k],alternative=None,urls=[u])
        first=make(req,[d("gate",A)],{A:"Fixture gating context"})
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        second=start(cur,waves,[d("later",B),d("dependent",D)],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0))
        origins=[first,second]
        p=prepare_multi_continuation_round(cur,waves,origins,**OPTS)
        self.assertEqual(p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[])
        self.assertEqual({x["url"]:x["status"] for x in p["continuation"]["leads"]},
                         {A:"BODY_CAPTURED_REVIEW_REQUIRED",B:"DEFERRED_PENDING_EXACT_RETAINED_REVIEW",D:"CURRENT_TASK_DEFERRED_OR_CHANGED"})
        reader=Reader({})
        with self.assertRaises(ValueError):
            start_multi_continuation_round(cur,waves,origins,**OPTS,expected_fingerprint=p["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(reader.reads,[])
        end=finish_retained(cur,waves,p)
        after=prepare_multi_continuation_round(end["next_request"],end["waves"],origins,**OPTS)
        self.assertCountEqual(after["round_preview"]["fresh_source_urls"],[B,D])
        self.assertEqual(len(after["continuation"]["leads"]),3)

    def test_distinct_known_failed_observation_requires_explicit_retry(self):
        req,ds=inputs()
        first=make(req,[dict(ds[2],urls=[A,C])],{A:"Fixture context",C:None},
                   max_urls_per_association=2)
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        p=prepare_continuation_round(cur,waves,first,**OPTS,retry_failed=True)
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[C])
        blocked=prepare_continuation_round(cur,waves,first,**OPTS)
        self.assertEqual(blocked["round_preview"]["fresh_source_urls"],[])
        self.assertEqual(next(x for x in blocked["continuation"]["leads"] if x["url"]==C)["status"],
                         "FAILED_READ_EXPLICIT_RETRY_REQUIRED")

    def test_lower_priority_retained_does_not_block_higher_direct(self):
        req=request();req["supplemental"]=[
            dict(key="lower",lever="buyer",priority="LATER",depends_on=[],question="Fixture lower?",
                 alternatives=[],decision="Resolve lower",evidence_needed="Primary fixture document"),
            dict(key="higher",lever="permissions",priority="BLOCKING",depends_on=[],question="Fixture higher?",
                 alternatives=[],decision="Resolve first",evidence_needed="Primary fixture document")]
        tasks={t.get("key",t["lever"]):t["task_id"] for t in build(req)["tasks"]}
        d=lambda k,u:dict(task_id=tasks[k],alternative=None,urls=[u])
        first=make(req,[d("lower",A)],{A:"Fixture context"})
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        second=start(cur,waves,[d("higher",B)],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0))
        p=prepare_multi_continuation_round(cur,waves,[first,second],**OPTS)
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
        self.assertTrue(p["continuation"]["retained_review_plan"]["batches"])

    def test_explicit_hold_does_not_create_hidden_priority_barrier(self):
        req,ds=inputs();r=make(req,[ds[0]],{A:"Fixture context"})
        done=complete(r,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        assoc={k:ds[0][k] for k in ("task_id","alternative")}
        second=start(cur,waves,[ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0,
                    defer_associations=[assoc]))
        p=prepare_multi_continuation_round(cur,waves,[r,second],**OPTS)
        self.assertEqual(p["round_preview"]["fresh_source_urls"],[B])
        self.assertFalse(p["continuation"]["retained_review_plan"]["batches"])

if __name__=="__main__":unittest.main()
