"""Replay the review and assessment from V4 Actions job 164420516613."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import runtime

NAME = 'prepaid_event_access'
PHASE = {
    "stage": "TARGETED_EVIDENCE_CORRECTION",
    "next_facets": [
        "service_unit_economics"
    ],
    "critical_unknowns": [
        "service_unit_economics: Missing direct operator cost"
    ]
}
RESULT = {
    "version": "unit-economics-v1",
    "known": {
        "payment_processing_fee": 0.029,
        "service_fee_per_ticket": 1.79,
        "marketplace_commission": 0.21
    },
    "unknown": [
        "ticket_revenue"
    ],
    "verdict": "UNRESOLVED",
    "decisive_unknown": "ticket_revenue",
    "question": "What is the average ticket price for a paid event unit in the ticketing market?",
    "search_terms": "event ticket price ticketing revenue event admission fees"
}


class OperatorCost(unittest.TestCase):
    def setUp(self):
        self.key = runtime.decisive_search_key(NAME, RESULT['question'])
        self.state = {'claims': {}, 'cycles': [], 'search_receipts': {self.key: {'attempts': 1}}}

    def test_respect_review_scope(self):
        for phase in (dict(PHASE, stage='COMMERCIAL_REVIEW_DUE'), dict(PHASE, next_facets=[]),
                      dict(PHASE, critical_unknowns=['service_unit_economics: Missing revenue'])):
            self.assertIs(runtime.reviewed_probe(self.state, NAME, phase, RESULT), RESULT)

    def test_keep_initial_search_and_retry(self):
        for receipts in ({}, {self.key: {'provider_errors': ['timeout'], 'attempts': 1}}):
            self.assertIs(runtime.reviewed_probe({'search_receipts': receipts}, NAME, PHASE, RESULT), RESULT)

    def test_execute_followup_once_under_separate_receipt(self):
        model = {'facets': {'service_unit_economics': {}}}
        empty = {'leads': [], 'query': 'q', 'provider_errors': []}
        with patch.object(runtime, 'state_at', return_value=self.state), \
             patch.object(runtime, 'commercial_model_maps', return_value={NAME: model}), \
             patch.object(runtime, 'candidate_lifecycle', return_value=PHASE), \
             patch.object(runtime, 'economics_of', return_value=RESULT), \
             patch.object(runtime, 'persist_state'), \
             patch.object(runtime.public_discovery, 'find_leads', return_value=empty) as search:
            question = runtime.decisive_question(self.state, NAME, model)
            self.assertIn('direct costs', question)
            runtime.search_decisive_action(SimpleNamespace(state='unused'), NAME, [])
            self.assertIn('direct operator costs', search.call_args.args[0])
            self.assertEqual(runtime.decisive_question(self.state, NAME, model), question)
            key = runtime.decisive_search_key(NAME, question)
            self.assertEqual(set(self.state['search_receipts']), {self.key, key})
            self.assertEqual(self.state['search_receipts'][key]['question'], question)
            self.assertEqual(RESULT['decisive_unknown'], 'ticket_revenue')
            self.assertIn('average ticket price', RESULT['question'])

    def test_frontier_keeps_price_lead_and_deduplicates_cost_search(self):
        import json
        from pathlib import Path
        import research_policy
        state = json.loads(Path('public-research-state.json').read_text())
        sources = json.loads(Path('research-tick.json').read_text())['sources']
        lifecycle, economics = runtime.candidate_lifecycle, runtime.economics_of
        def actions():
            with patch.object(runtime, 'candidate_lifecycle', side_effect=lambda s,n,m: PHASE if n == NAME else lifecycle(s,n,m)), \
                 patch.object(runtime, 'economics_of', side_effect=lambda s,n,m: RESULT if n == NAME else economics(s,n,m)), \
                 patch.object(research_policy, 'select', wraps=research_policy.select) as select:
                runtime.mechanism_frontier(state, sources, autonomous=True)
                return [a for a in select.call_args.args[0] if a['model'] == NAME]
        state['search_receipts'][self.key] = {'attempts': 1, 'lead_ids': ['fixture']}
        state.setdefault('public_discovery_leads', {})['fixture'] = {
            'row': {'url': 'https://tickets.example.org/price', 'business_model': NAME,
                    'mechanism': 'service_unit_economics', 'question': RESULT['question']},
            'title': 'Paid ticket prices', 'provider': 'bing_rss', 'query': 'ticket price',
            'authority': 'UNVERIFIED_DISCOVERY_METADATA_ONLY'}
        question = runtime.reviewed_probe(state, NAME, PHASE, RESULT)['question']
        key = runtime.decisive_search_key(NAME, question)
        state['search_receipts'].pop(key, None)
        first = actions()
        self.assertTrue(any(a['kind'] == 'direct_deep' and a['question'] == RESULT['question'] for a in first))
        self.assertEqual(sum(a['kind'] == 'source_search' and a['question'] == question for a in first), 1)
        state['search_receipts'][key] = {'attempts': 1, 'provider_errors': []}
        self.assertFalse(any(a['kind'] == 'source_search' and a['question'] == question for a in actions()))

    def test_saved_review_lists_cost_alongside_other_missing_inputs(self):
        for gaps in ('buyer, value, cost', 'cost and buyer', 'value, and direct costs'):
            phase = dict(PHASE, critical_unknowns=['service_unit_economics: Missing ' + gaps])
            self.assertIn('direct costs', runtime.reviewed_probe(self.state, NAME, phase, RESULT)['question'])
        for gaps in ('buyer, cost verified', 'value of cost savings', 'buyer, customer cost'):
            phase = dict(PHASE, critical_unknowns=['service_unit_economics: Missing ' + gaps])
            self.assertIs(runtime.reviewed_probe(self.state, NAME, phase, RESULT), RESULT)
