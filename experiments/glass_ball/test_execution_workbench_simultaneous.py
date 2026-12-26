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
            retry=start(req,list(history),[d],**OPTS,source_reader=Reader({}))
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
        self.assertEqual(hashes(pending(merge_context(after_b,[original,b,c]),tid)),
                         {c["collection"]["pages"][0]["text_sha256"]})
        after_c=dict(req,as_of="2026-12-28T00:00:00Z")
        self.assertFalse(pending(merge_context(after_c,[original,b,c]),tid))

if __name__=="__main__":unittest.main()
