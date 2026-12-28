"""Recorded retrieval cutoff, not proof of historical source truth."""
import copy
import json
import os
from pathlib import Path
import unittest
from brain_handoff import prepare
from test_objective_scope import scoped_case
from test_local_term_refs import CID
from test_plan_integration import invoke
from plan_integration import review_context_matches

def change_cutoff(s,p,g,day):
    g['objective_scope']['as_of']=day
    g['objective_scope']['evidence_not_before']='2026-12-01'
    p['local_scope']['as_of']=day
    ref=p['gb2_binding']['local_term_refs']['price'][0]
    ref['scope']['as_of']=day
    _,m=prepare(s,CID)
    ref['source_sha256']=m['sha256']

class ObjectiveSourceCutoff(unittest.TestCase):
    def assert_held(self,s,p,g):
        b=invoke(s,[p],g)['proposals'][0]['gb2_binding']
        self.assertEqual(b['status'],'LOCAL_TERM_REFERENCE_INVALID')
        self.assertTrue(any(CID in issue and 'retriev' in issue.lower() for issue in b['local_reference_errors']))
        self.assertNotIn('objective_fit_review_request',b)
        self.assertNotIn('source_to_local_translation_request',b)
        self.assertFalse(b['execution_authorized'])
    def test_retrieved_after_objective_even_if_asserted_current(self):
        s,p,g=scoped_case()
        change_cutoff(s,p,g,'2026-12-18')
        self.assert_held(s,p,g)
    def test_future_source_not_mapped_but_cited_also_held(self):
        s,p,g=scoped_case()
        change_cutoff(s,p,g,'2026-12-18')
        del p['gb2_binding']['local_term_refs']
        self.assert_held(s,p,g)
    def test_malformed_retrieval_held_and_same_day_allowed_as_context_only(self):
        for stamp in ('not-a-date','2026-12-22T01:00:00','2026-12-22'):
            with self.subTest(stamp=stamp):
                s,p,g=scoped_case();s['claims'][CID]['retrieved_at']=stamp
                change_cutoff(s,p,g,'2026-12-22');self.assert_held(s,p,g)
        s,p,g=scoped_case();change_cutoff(s,p,g,'2026-12-22')
        b=invoke(s,[p],g)['proposals'][0]['gb2_binding']
        self.assertIn('source_to_local_translation_request',b)
        self.assertFalse(b['local_evidence_links']['price'][0]['local_scope_verified'])
        self.assertFalse(b['execution_authorized'])
    def test_rehashed_context_direct_recheck(self):
        s,p,g=scoped_case();change_cutoff(s,p,g,'2026-12-18')
        body,m=prepare(s,CID)
        # The earlier implementation treated the exact asserted date as enough.
        retained={CID:{'excerpt':body,'admission_manifest':m}}
        raw=p['gb2_binding'];terms={'price':900}
        from plan_integration import local_evidence_links
        links,_=local_evidence_links(raw,p,terms,retained,s['claims'],translation=True)
        refs={'transaction_unit':raw['transaction_unit'],'local_term_refs':raw['local_term_refs']}
        links['price'][0]['asserted_objective_scope_match']=True
        local={'price':{'submitted_source_context':links['price']}}
        self.assertFalse(review_context_matches(local,retained,refs,p,terms,g,translation=True))
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact original ledger required')
    def test_actual_retained_source_retrieved_after_historical_goal_cutoff(self):
        actual=json.loads(Path(os.environ['GOAL2_REAL_LEDGER']).read_text())
        c=actual['claims'][CID]
        self.assertTrue(c['retrieved_at'].startswith('2026-12-22T'))
        cycle=next(x for x in actual['cycles'] if x.get('id')==c['cycle'])
        s,p,g=scoped_case();s['claims']={CID:c};s['cycles']=[cycle]
        change_cutoff(s,p,g,'2026-12-18')
        self.assert_held(s,p,g)
        change_cutoff(s,p,g,'2026-12-24')
        b=invoke(s,[p],g)['proposals'][0]['gb2_binding']
        self.assertIn('source_to_local_translation_request',b)
        self.assertFalse(b['local_evidence_links']['price'][0]['literal_numeric_match'])
        self.assertFalse(b['local_evidence_links']['price'][0]['local_scope_verified'])
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
