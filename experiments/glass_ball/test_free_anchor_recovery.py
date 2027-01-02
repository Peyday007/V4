import json
import unittest
from pathlib import Path
import research_preflight as pf


class FreeAnchorRecovery(unittest.TestCase):
    def test_unpriced_proposals_only_get_free_questions(self):
        candidates = {
            'service_a': dict(origin='proposed', business='Stores pay for packing',
                              biggest_doubt='Buyer alternatives and competition', price_is_published_in='a claimed guide'),
            'service_b': dict(origin='proposed', business='Stores pay for delivery', price_is_published_in='a claimed guide'),
            'bare': dict(origin='proposed'),
            'existing': dict(origin='existing_ledger')}
        state = {'investigations': {'candidates': candidates, 'dossiers': {}},
                 'commercial_model_maps': {'existing': {'facets': {}}}}
        before = pf.fingerprint(state)
        plan = pf.prepare_plan(state)
        rows = {r['name']:r for r in plan['candidates']}
        self.assertEqual(set(rows), {'service_a','service_b'})
        for name,row in rows.items():
            self.assertFalse(pf.inv.priced(dict(candidates[name],name=name), []))
            self.assertEqual(len(row['queries']), 1)
            self.assertTrue(row['free_anchor_only'])
            self.assertFalse(row['price_page'] or row['retained_findings'])
        self.assertEqual(rows['service_a']['queries'][0]['decision_target'], 'dimension_competition')
        self.assertEqual(rows['service_b']['queries'][0]['decision_target'], 'dimension_unit_margin')
        self.assertEqual(plan['anchor_deferrals'], {'bare':'missing_transaction_scope','existing':'mapped_scope_review'})
        self.assertEqual(pf.fingerprint(state), before)
        self.assertEqual(plan['decision_evidence_readiness'], 'NOT_VERIFIED')

    def test_ledger_scoped_probe_survives_bounded_collection(self):
        state = json.loads(Path('public-research-state.json').read_text())
        name = 'municipal_mosquito_larvicide_application'
        book = state['investigations']
        if name not in book['candidates'] or book['dossiers'].get(name):
            self.skipTest('saved case advanced')
        candidate = dict(book['candidates'][name], name=name)
        if pf.inv.priced(candidate, []):
            self.skipTest('price anchor already available')
        expected = pf.inv.prior_decision_query(candidate, [])
        plan = pf.prepare_plan(state)
        self.assertTrue(any(name in q['candidates'] and q['phrase']==expected['phrase'] for q in plan['queries'][:36]))
        class Empty:
            def search(self, query):
                return []
        result = pf.collect(plan, Empty(), str, max_queries=36, max_anchors=0)
        self.assertTrue(any(q['phrase']==expected['phrase'] for q in result['search_cache']))
        self.assertEqual(result['prepared_candidate_count'], 0)
        self.assertIsNone(result['decision_evidence_ready_candidate_count'])
