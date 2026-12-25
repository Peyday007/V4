"""Explicit monetary and observation-date scope; no local commercial proof."""
import copy
import json
import os
from pathlib import Path
import unittest
import investigation
import qualification
import test_local_term_refs
from test_plan_integration import invoke
from test_structural import GOAL

def scoped_case():
    s,_,p,g=test_local_term_refs.LocalTermRefs().case()
    scope={'currency':'USD','geography':'Detroit, Michigan','as_of':'2026-12-24'}
    g['objective_scope']=dict(scope,evidence_not_before='2026-12-01')
    p['local_scope']=scope.copy()
    return s,p,g

class ScopedObjective(unittest.TestCase):
    def test_matches_declared_objective_currency_geography_and_window_but_unknown_source_currency_requires_translation(self):
        s,p,g=scoped_case();r=invoke(s,[p],g);a=r['proposals'][0]
        self.assertEqual(r['objective_contract']['scope'],g['objective_scope'])
        self.assertIsNone(r['gb2_integration']['construction_worksheets'][0]['source_arithmetic_scenario'])
        self.assertEqual(a['scope_contract']['status'],'ASSERTED_SCOPE_MATCH_NOT_VERIFIED')
        self.assertEqual(a['scope_contract']['currency'],'USD')
        self.assertTrue(a['conditional_cash']['meets_target'])
        b=a['gb2_binding']
        self.assertEqual(b['numeric_reconciliation']['status'],'TRANSLATION_REQUIRED')
        self.assertIsNone(b['numeric_reconciliation']['declared_source_currency'])
        self.assertNotIn('objective_fit_review_request',b)
        req=b['source_to_local_translation_request']
        self.assertEqual(req['local_terms']['local_scope']['proposed_value'],p['local_scope'])
        ref=b['local_evidence_links']['price'][0]
        self.assertTrue(ref['asserted_objective_scope_match'])
        self.assertFalse(ref['local_scope_verified'])
        self.assertFalse(r['execution_authorized'])
    def test_scope_mismatch_and_missing_local_scope_prevent_numeric_audit(self):
        s,p,g=scoped_case()
        bad=[]
        for field,val in [('currency','CAD'),('geography','Windsor, Ontario'),('as_of','2026-12-25')]:
            q=copy.deepcopy(p);q['local_scope'][field]=val;bad.append(q)
        q=copy.deepcopy(p);del q['local_scope'];bad.append(q)
        r=invoke(s,bad,g)
        self.assertEqual([x['verdict'] for x in r['proposals']],['OBJECTIVE_SCOPE_MISMATCH']*3+['MISSING_LOCAL_SCOPE'])
        for a in r['proposals']:
            self.assertNotIn('conditional_cash',a)
            self.assertNotIn('objective_fit_review_request',a['gb2_binding'])
            self.assertFalse(a['execution_authorized'])
        other=copy.deepcopy(g);del other['objective_scope']
        a=invoke(s,[p],other)['proposals'][0]
        self.assertEqual(a['verdict'],'OBJECTIVE_SCOPE_REQUIRED')
        self.assertNotIn('conditional_cash',a)
    def test_wrong_or_stale_asserted_local_term_reference_stops_review(self):
        s,p,g=scoped_case()
        for field,val in [('currency','CAD'),('geography','Windsor, Ontario'),
                          ('as_of','2026-11-30'),('as_of','2026-12-25')]:
            q=copy.deepcopy(p);q['gb2_binding']['local_term_refs']['price'][0]['scope'][field]=val
            a=invoke(s,[q],g)['proposals'][0]
            self.assertEqual(a['gb2_binding']['status'],'LOCAL_TERM_REFERENCE_INVALID',field)
            self.assertNotIn('source_to_local_translation_request',a['gb2_binding'])
            self.assertFalse(a['execution_authorized'])
    def test_explicit_source_currency_mismatch_not_silently_equated(self):
        s,p,g=scoped_case()
        for src in ('CAD','USD'):
            state=copy.deepcopy(s);q=copy.deepcopy(p)
            d=state['investigations']['dossiers']['freight'][-1]
            d['model']['unit']=src+' per completed shipment'
            d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
            packet=qualification.review_packets(state)[0]
            q['gb2_binding']['packet_fingerprint']=packet['fingerprint']
            q['gb2_binding']['transaction_unit']=d['model']['unit']
            q['gb2_binding']['local_term_refs']['price'][0]['scope']['transaction_unit']=d['model']['unit']
            b=invoke(state,[q],g)['proposals'][0]['gb2_binding']
            if src=='CAD':
                self.assertEqual(b['numeric_reconciliation']['status'],'TRANSLATION_REQUIRED')
                self.assertEqual(b['numeric_reconciliation']['declared_source_currency'],'CAD')
                self.assertNotIn('objective_fit_review_request',b)
            else:
                self.assertEqual(b['numeric_reconciliation']['status'],'EXACT_ARITHMETIC_MATCH_ONLY')
                self.assertIn('objective_fit_review_request',b)
            self.assertFalse(b['economic_input_verified'])
    def test_invalid_goal_scope_blocks_without_default_or_currency_inference(self):
        s,p,g=scoped_case()
        for bad in (dict(g['objective_scope'],evidence_not_before='2026-12-25'),
                    dict(g['objective_scope'],currency='$'),
                    dict(g['objective_scope'],geography=''),
                    dict(g['objective_scope'],as_of='Dec 24'),None):
            result=invoke(s,[p],dict(g,objective_scope=bad))
            self.assertEqual(result['verdict'],'INVALID_OBJECTIVE_SCOPE')
            self.assertEqual(result['proposals'],[])
            self.assertIsNone(result['gb2_integration']['selected_plan'])
            self.assertFalse(result['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable real ledger required')
    def test_actual_gateway_context_stale_scope_not_review_proof(self):
        from brain_handoff import prepare
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        actual=json.loads(path.read_text());s,p,g=scoped_case();cid=test_local_term_refs.CID
        c=actual['claims'][cid]
        s['claims']={cid:c};s['cycles']=[next(x for x in actual['cycles'] if x.get('id')==c.get('cycle'))]
        body,manifest=prepare(s,cid)
        ref=p['gb2_binding']['local_term_refs']['price'][0]
        ref['source_sha256']=manifest['sha256']
        a=invoke(s,[p],g)['proposals'][0]['gb2_binding']
        self.assertFalse(a['local_evidence_links']['price'][0]['literal_numeric_match'])
        self.assertFalse(a['local_evidence_links']['price'][0]['local_scope_verified'])
        q=copy.deepcopy(p);q['gb2_binding']['local_term_refs']['price'][0]['scope']['as_of']='2026-11-30'
        self.assertEqual(invoke(s,[q],g)['proposals'][0]['gb2_binding']['status'],'LOCAL_TERM_REFERENCE_INVALID')
        actual_result=invoke(path,[p],g)
        self.assertIsNone(actual_result['gb2_integration']['selected_plan'])
        self.assertEqual(actual_result['gb2_integration']['authenticated_qualified_count'],0)
    def test_complex_cash_audits_use_same_scope_boundary(self):
        import test_batch_cash, test_recurring_cash
        s,p,g=scoped_case()
        local=p['local_scope']
        batch=test_batch_cash.BatchCashTest().terms()
        batch['local_scope']=dict(local,currency='CAD')
        recurring=test_recurring_cash.proposal(local_scope=dict(local,geography='Windsor, Ontario'))
        out=invoke(s,[batch,recurring],g)['proposals']
        self.assertEqual([a['verdict'] for a in out],['OBJECTIVE_SCOPE_MISMATCH']*2)
        self.assertNotIn('conditional_batch_audit',out[0])
        self.assertNotIn('conditional_recurring_audit',out[1])
        recurring['local_scope']=local.copy()
        a=invoke(s,[recurring],g)['proposals'][0]
        self.assertEqual(a['scope_contract']['status'],'ASSERTED_SCOPE_MATCH_NOT_VERIFIED')
        self.assertIn('conditional_recurring_audit',a)
        self.assertFalse(a['execution_authorized'])
    def test_explicit_scope_revision_changes_exact_request_and_reference_window(self):
        s,p,g=scoped_case()
        first=invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        newer=copy.deepcopy(g);newer['objective_scope']['evidence_not_before']='2026-12-20'
        second=invoke(s,[p],newer)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotEqual(first['fingerprint'],second['fingerprint'])
        newer['objective_scope']['evidence_not_before']='2026-12-23'
        b=invoke(s,[p],newer)['proposals'][0]['gb2_binding']
        self.assertEqual(b['status'],'LOCAL_TERM_REFERENCE_INVALID')
        self.assertNotIn('source_to_local_translation_request',b)
    def test_legacy_unscoped_arithmetic_stays_explicitly_unverified(self):
        s,_,p,g=test_local_term_refs.LocalTermRefs().case()
        r=invoke(s,[p],g);a=r['proposals'][0]
        self.assertIsNone(r['objective_contract']['scope'])
        self.assertEqual(a['scope_contract']['status'],'UNSCOPED_CONDITIONAL_ONLY')
        self.assertTrue(a['conditional_cash']['meets_target'])
        self.assertFalse(a['execution_authorized'])
