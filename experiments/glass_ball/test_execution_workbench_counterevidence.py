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
    def test_cross_task_changed_body_forces_new_read_even_ready(self):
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
            self.assertEqual(r.reads,[A])
            self.assertEqual(len(actual["collection"]["review_items"]),1)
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
        for waves in ([old,late],[late,old]):
            out=start(later,waves,[d],**OPTS,source_reader=Reader({}))
            self.assertEqual(out["directives"],[d])
            self.assertEqual(len(out["collection"]["review_items"]),1)
            self.assertFalse(out["execution_authorized"])
if __name__=='__main__':unittest.main()
