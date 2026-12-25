"""Transport-only regression of exact preflight projection, not market proof."""
import os
import unittest
from pathlib import Path
from goal4_review_scope_replay import load_module

PATH=os.environ.get('GOAL4_PREFLIGHT_SOURCE')
class Offline:
    def __init__(self, searches, readable):
        self.searches=searches; self.readable=readable
        self.errors=[]; self.reads=[]
    def search(self, q):
        return self.searches[q['phrase']]
    def read(self, hit, parse):
        url=hit['url']; self.reads.append(url)
        if url not in self.readable: raise ValueError('controlled source read failure')
        return 'Controlled transport-only text. '*30

def hit(url):
    return dict(kind='web',url=url,title='',snippet='')

def plan(entries):
    candidates=[]; queries={}
    for name, phrase, direct in entries:
        q=dict(kind='web',phrase=phrase,to_learn=name+' distinct scope',decision_target='dimension_supplier_access')
        candidates.append(dict(name=name,queries=[q],focus_question=q,focus_sources=[hit(u) for u in direct]))
        queries.setdefault(phrase,dict(q,candidates=[]))['candidates'].append(name)
    return dict(candidates=candidates,queries=list(queries.values()),ledger_fingerprint='controlled')

@unittest.skipUnless(PATH,'exact owner preflight projection supplied')
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.pre=load_module(Path(PATH),'preflight_recovery')
    def test_wholesale_transport_gap_uses_one_unused_search_lead(self):
        # Actual run 51802283696 had these two leads and zero review items.
        # Failure injection and reserve URL/body are strictly controlled.
        a='https://www.faire.com/brands/pricing'; b='https://www.faire.com/tos-retailer'
        c='https://example.com/controlled-fallback'; d='https://example.com/controlled-other'
        phrase='wholesale retailer supplier'
        s=Offline({phrase:[hit(c),hit(d)]},{c,d})
        out=self.pre.collect(plan([('wholesale_product_distribution',phrase,[a,b])]),s,str,pages_per_query=2)
        self.assertEqual(s.reads,[a,b,c])
        self.assertEqual(out['candidate_pages'],{'wholesale_product_distribution':[c]})
        self.assertEqual(out['decision_evidence_readiness'],'NOT_VERIFIED')
        self.assertEqual(out['recovery_read_count'],1)
        self.assertEqual({e['url'] for e in out['retrieval_errors']},{a,b})
        for e in out['retrieval_errors']:
            self.assertEqual(e['questions'][0]['candidate'],'wholesale_product_distribution')
            self.assertEqual(e['phase'],'initial')
        self.assertEqual(out['question_screen_receipts'][0]['decision_target'],'dimension_supplier_access')
    def test_successful_initial_question_never_adds_recovery(self):
        a='https://example.com/a';b='https://example.com/b';c='https://example.com/c'
        s=Offline({'supplier access':[hit(c)]},{a,c})
        out=self.pre.collect(plan([('x','supplier access',[a,b])]),s,str,pages_per_query=2)
        self.assertEqual(s.reads,[a,b]); self.assertEqual(out['recovery_read_count'],0)
    def test_failed_reserve_does_not_retry_or_admit(self):
        a='https://example.com/a'; b='https://example.com/b'; c='https://example.com/c'
        s=Offline({'supplier access':[hit(b),hit(c)]},{c})
        out=self.pre.collect(plan([('x','supplier access',[a])]),s,str,pages_per_query=1)
        self.assertEqual(s.reads,[a,b]); self.assertEqual(out['candidate_pages'],{})
        self.assertEqual(out['prepared_candidate_count'],0)
        self.assertEqual(out['recovery_read_count'],1)
        self.assertEqual(out['retrieval_errors'][-1]['phase'],'recovery')
    def test_shared_reserve_read_once_preserves_each_candidate_question(self):
        a='https://example.com/a'; b='https://example.com/b'; c='https://example.com/c'
        s=Offline({'supplier access':[hit(c)],'supplier terms':[hit(c)]},{c})
        out=self.pre.collect(plan([('x','supplier access',[a]),('y','supplier terms',[b])]),s,str,pages_per_query=1)
        self.assertCountEqual(s.reads,[a,b,c]); self.assertEqual(out['recovery_read_count'],1)
        self.assertEqual({(r['candidate'],r['to_learn']) for r in out['question_screen_receipts']},
                         {('x','x distinct scope'),('y','y distinct scope')})
    def test_existing_success_from_other_query_reused_without_refetch(self):
        a='https://example.com/a'; c='https://example.com/c'
        s=Offline({'supplier access':[hit(c)],'supplier terms':[]},{c})
        out=self.pre.collect(plan([('x','supplier access',[a]),('y','supplier terms',[c])]),s,str,pages_per_query=1)
        self.assertCountEqual(s.reads,[a,c]); self.assertEqual(out['recovery_read_count'],0)
        self.assertEqual(out['candidate_pages'],{'x':[c],'y':[c]})
