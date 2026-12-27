"""Controlled held-out mechanisms: exclusions are not positive evidence."""
import copy
import json
import unittest

from execution_workbench import build
from execution_workbench_round import start, complete, _covered_associations
from execution_workbench_query_progress import prepare_query_progress, start_query_progress
from execution_workbench_empty_search_dependency_benchmark import CASES
from test_execution_workbench_empty_query_progress import fixture
from test_execution_workbench_query_progress import notes

A, B, C = ('https://fixture.example/matched', 'https://fixture.example/excluded',
           'https://fixture.example/other-alternative')
CUTOFF = '2027-01-04T12:00:00Z'
BUDGET = dict(max_queries=1, max_urls_per_association=2, max_unique_urls=2, max_fresh_reads=2)

class Transport:
    def __init__(self, urls):
        self.urls = urls
        self.searches, self.reads = [], []
    def search(self, q):
        self.searches.append(q['phrase'])
        return [dict(kind='web', url=u) for u in self.urls]
    def read(self, item, parse):
        self.reads.append(item['url'])
        return 'Controlled exact fixture body for ' + item['url']

def setup(case, disposition='OUT_OF_SCOPE'):
    q, _, opts = fixture(case, anchored=False)
    q['supplemental'][0].update(alternatives=['Alternative A','Alternative B'],
                                question='Compare matched scope and service limits')
    w = build(q)
    ids = {t['key']:t['task_id'] for t in w['tasks'] if t.get('key')}
    tid = ids['first_gate']
    anchors = [dict(task_id=tid, alternative=a, scope_anchor=case[1],
                    alternative_anchor=a, intent=q['supplemental'][0]['question'])
               for a in ['Alternative A','Alternative B']]
    opts = dict(opts, **BUDGET, anchors=anchors)
    first = Transport([A,B])
    r = start(q, [], [], **opts, search_reader=first, source_reader=first)
    assert len(first.searches)==1 and first.reads == [A,B]
    assert {i['alternative'] for i in r['collection']['review_items']}=={'Alternative A'}
    ns = notes(r)
    ns[1]['classification']=disposition
    if disposition=='OUT_OF_SCOPE_ONLY':
        for n in ns: n['classification']='OUT_OF_SCOPE'
    if disposition=='UNREVIEWED':
        ns=ns[:1]
    out = complete(r, ns, recheck_by=CUTOFF)
    return dict(out['next_request'], as_of='2027-01-04T10:00:00Z'), out['waves'], r, opts, tid, first

def case_trace(case):
    q, waves, r, opts, tid, first = setup(case)
    p = prepare_query_progress(q, waves, [r], **BUDGET)
    # Competent indexed manual baseline retains the exact exclusion and uses
    # the one permitted search for the genuinely uncovered alternative.
    manual = Transport([C])
    other = [a for a in opts['anchors'] if a['alternative']=='Alternative B']
    ref = start(q,waves,[],**dict(opts,anchors=other,
        defer_associations=opts['defer_associations']+[dict(task_id=tid,alternative='Alternative A')]),
        search_reader=manual,source_reader=manual)
    auto=Transport([C])
    rr=start_query_progress(q,waves,[r],**BUDGET,expected_fingerprint=p['progress_fingerprint'],
                            search_reader=auto,source_reader=auto)
    out=complete(rr,notes(rr),recheck_by=CUTOFF)
    parity=(auto.searches==manual.searches and auto.reads==manual.reads
            and rr['query_plan']['queries']==ref['query_plan']['queries']
            and rr['directives']==ref['directives'])
    return dict(fixture=case[0], initial_query=first.searches[0], actual_query=auto.searches[0],
                manual_query=manual.searches[0], repeat=int(auto.searches==first.searches),
                review_alternatives=[i['alternative'] for i in rr['collection']['review_items']],
                source_reads=len(auto.reads), manual_trace_parity=parity,
                retained_exact_exclusion=out['waves'][0]==waves[0],
                provisional_ready=any(x['task_id']==tid and x['status']=='CONTEXT_READY' for x in out['findings']),
                execution_authorized=out['execution_authorized'])

class ScopeExclusionProgressTests(unittest.TestCase):
    def test_four_independent_mechanisms_match_indexed_manual_trace(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                r=case_trace(case)
                self.assertTrue(r['manual_trace_parity'],r)
                self.assertEqual(r['repeat'],0)
                self.assertEqual(r['review_alternatives'],['Alternative B'])
                self.assertTrue(r['retained_exact_exclusion'])
                self.assertTrue(r['provisional_ready'])
                self.assertFalse(r['execution_authorized'])

    def test_non_support_or_unresolved_never_counts_as_covered(self):
        from execution_workbench_retention import merge_context
        for disposition in ['OUT_OF_SCOPE_ONLY','PARTIAL','UNKNOWN','CONTRADICTS','UNREVIEWED']:
            with self.subTest(disposition=disposition):
                q,waves,_,_,tid,_=setup(CASES[0],disposition)
                m=merge_context(q,waves)
                self.assertNotIn(dict(task_id=tid,alternative='Alternative A'),
                                 _covered_associations(m,m['workbench']))

    def test_disputed_exact_quote_does_not_become_neutral_exclusion(self):
        from execution_workbench_retention import merge_context
        q,waves,_,_,tid,_=setup(CASES[0])
        disputed=copy.deepcopy(waves[0])
        disputed['notes'][0]['classification']='OUT_OF_SCOPE'
        m=merge_context(q,[*waves,disputed])
        self.assertNotIn(dict(task_id=tid,alternative='Alternative A'),
                         _covered_associations(m,m['workbench']))

    def test_explicit_new_source_for_covered_alternative_remains_reviewable(self):
        q,waves,_,opts,tid,_=setup(CASES[0])
        t=Transport([C])
        d=[dict(task_id=tid,alternative='Alternative A',urls=[C])]
        r=start(q,waves,d,**opts,source_reader=t)
        self.assertEqual(t.reads,[C])
        self.assertEqual([i['alternative'] for i in r['collection']['review_items']],['Alternative A'])

    def test_changed_url_and_expiry_prevent_reuse(self):
        from execution_workbench_retention import merge_context
        q,waves,_,_,tid,_=setup(CASES[0])
        m=merge_context(q,waves)
        for url in [A,B]:
            self.assertNotIn(dict(task_id=tid,alternative='Alternative A'),
                _covered_associations(m,m['workbench'],changed_urls=[url]))
        future=dict(q,as_of='2027-01-04T13:00:00Z')
        m=merge_context(future,waves)
        self.assertNotIn(dict(task_id=tid,alternative='Alternative A'),_covered_associations(m,m['workbench']))

if __name__=='__main__':
    unittest.main()
