"""Exact body version selection, synthetic archive only."""
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_retention import merge_context
from execution_workbench_cli import dispatch
from test_execution_workbench_simultaneous import wave,pending,CUTOFF
from test_execution_workbench_sources import inputs,A,B
from test_execution_workbench_cache import later_wave

def selector(w,url=A):
    p=next(p for p in w["collection"]["pages"] if p["url"]==url)
    return dict(url=url,original_wave_fingerprint=_fingerprint(w),text_sha256=p["text_sha256"])

def collect_version(q,ds,h,sel):
    return dispatch(dict(operation="collect_retained_version",request=q,directives=ds,waves=h,selections=sel))

class SelectedVersion(unittest.TestCase):
    def test_competing_active_originals_are_reviewable_without_extra_reads(self):
        req,ds=inputs();d=ds[2];tid=d["task_id"]
        old=wave(req,d,"Original")
        first=wave(req,ds[0],"Version B",stamp="2026-12-25T02:00:00Z")
        second=wave(req,ds[0],"Version C",stamp="2026-12-25T03:00:00Z")
        history=[old,first,second]
        q=dict(req,as_of="2026-12-26T00:00:00Z")
        self.assertEqual(len(pending(merge_context(q,history),tid)),2)
        for selected,remaining in [(first,1),(second,0)]:
            collection=collect_version(q,[d],history,[selector(selected)])
            self.assertEqual(collection["metrics"]["reader_calls"],0)
            self.assertEqual(collection["reused_pages"][0]["original_wave_fingerprint"],_fingerprint(selected))
            self.assertEqual(collection["pages"][0],selected["collection"]["pages"][0])
            self.assertFalse(collection["source_freshness_authenticated"])
            self.assertFalse(collection["execution_authorized"])
            history.append(later_wave(q,[d],collection))
            out=merge_context(q,history)
            self.assertEqual(len(pending(out,tid)),remaining)
            self.assertFalse(out["execution_authorized"])
        self.assertIn(tid,{t["task_id"] for t in out["workbench"]["review_queue"]})
        self.assertEqual(len(history),5)

    def test_selection_cannot_evade_scope_clock_version_or_lineage_gates(self):
        req,ds=inputs();d=ds[2]
        old=wave(req,d,"Original")
        changed=wave(req,ds[0],"Later body",stamp="2026-12-25T02:00:00Z",cutoff="2026-12-27T00:00:00Z")
        h=[old,changed]
        s=selector(changed)
        for bad in ([],[dict(s,text_sha256="0"*64)],[dict(s,original_wave_fingerprint="0"*64)],[s,s],
                    [dict(s,url=B)]):
            with self.assertRaises(ValueError):collect_version(req,[d],h,bad)
        later=dict(req,as_of="2026-12-27T00:00:00Z")
        for selected in (old,changed):
            with self.assertRaises(ValueError):collect_version(later,[d],h,[selector(selected)])
        failure=wave(req,d,None,stamp="2026-12-25T03:00:00Z")
        with self.assertRaises(ValueError):collect_version(req,[d],h+[failure],[s])
        # Exact active root whose cutoff is shorter remains bounded.
        c=collect_version(req,[d],h,[s])
        with self.assertRaises(ValueError):merge_context(req,h+[later_wave(req,[d],c,cutoff=CUTOFF)])
        valid=later_wave(req,[d],c,cutoff=changed["recheck_by"])
        with self.assertRaises(ValueError):collect_version(req,[d],h+[valid],[selector(valid)])
        with self.assertRaises(ValueError):merge_context(req,[valid])

if __name__=="__main__":unittest.main()
