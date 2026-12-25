import json
import unittest
from pathlib import Path
import investigation as inv
import gpu_session
import runtime

class LegacyReuse(unittest.TestCase):
    def test_actual_ledger_adopts_old_evidence_and_preserves_refinement(self):
        ledger = json.loads(Path(gpu_session.LEDGER).read_text())
        before = json.dumps(ledger['claims'], sort_keys=True)
        maps = runtime.commercial_model_maps(ledger, json.loads(gpu_session.CATALOG.read_text())['sources'])
        packets = inv.legacy_contexts(ledger, maps)
        inv.adopt(ledger, {}, packets)
        book = ledger['investigations']
        for name in ('freight_brokerage', 'independent_service_delivery', 'prepaid_event_access', 'pooled_local_advertising'):
            self.assertGreater(len(packets[name]['evidence']), 0)
            self.assertTrue(inv.priced(book['candidates'][name], []))
        self.assertTrue(book['candidates']['pooled_local_advertising']['refinement_only'])
        self.assertNotIn('general_business_economics', packets)
        self.assertEqual(json.dumps(ledger['claims'], sort_keys=True), before)
        self.assertEqual(packets['freight_brokerage']['review_unknowns'], ['candidate review shape/evidence mismatch'])

    def test_actual_unpriced_hypothesis_earns_one_transaction_specific_probe(self):
        ledger = json.loads(Path(gpu_session.LEDGER).read_text())
        name = 'certified_skill_transfer_platform'
        candidate = ledger['investigations']['candidates'][name]
        self.assertTrue(candidate['payer'] and candidate['value'])
        self.assertTrue(inv.priced(candidate, []))
        # Failure to find an economic anchor must not consume paid time forever.
        failed = {'economic_profile': 'transaction_specific', 'result': None, 'version': inv.VERSION}
        self.assertFalse(inv.priced(candidate, [failed]))
        # A home-service model does not settle a different kind of transaction.
        wrongly_framed = {'version': inv.VERSION, 'verdict': 'ABANDONED', 'result': {'best': -1}}
        self.assertTrue(inv.priced(candidate, [wrongly_framed]))
        searches=[]
        class EmptySources:
            def search(self, request):
                searches.append(request)
                return []
        def ask(step, instruction, data, _):
            self.assertEqual(step, 'frame')
            self.assertIn('ONE concrete transaction', instruction)
            self.assertEqual(data['retained_exact_quotes'], [])
            return {'business':'training', 'customer':'employer', 'job':'one session', 'searches':[]}
        d = inv.investigate(dict(candidate, name=name), [], ask, EmptySources(), str, standing={'costs':{},'leads':{}})
        self.assertEqual(d['economic_profile'], 'transaction_specific')
        self.assertTrue(searches and searches[0]['decision_target']=='published_price')
        self.assertEqual(d['verdict'], 'OPEN')

    def test_actual_retained_general_search_strings_are_not_lost(self):
        # Historical general-model gap searches used raw strings. Their wording
        # changes as research appends dossiers; assert the preserved input, not
        # a word from the most recent dossier at the time this test was written.
        ledger=json.loads(Path(gpu_session.LEDGER).read_text())
        historical = [d.get('model', {}).get('next_searches')
                      for d in ledger['investigations']['dossiers']['freight_brokerage']
                      if isinstance(d.get('model'), dict)]
        raw_batches = [rows for rows in historical if isinstance(rows, list)
                       and 0 < len(rows) <= 5
                       and all(isinstance(r, str) and r.startswith('web:') and
                               4 < len(r) <= 200 and 'http' not in r.lower() for r in rows)]
        self.assertTrue(raw_batches, 'retained historical string-search fixture missing')
        for rows in raw_batches:
            with self.subTest(rows=rows):
                done=set()
                got=inv.tidy_searches(rows,done,5)
                self.assertEqual([r['to_learn'] for r in got], [r.strip() for r in rows])
                self.assertTrue(all(r['kind']=='web' and r['phrase'] for r in got))
                self.assertEqual(inv.tidy_searches(rows,done,5),[])
        self.assertEqual(inv.tidy_searches(['https://example.com/x',''],set(),5),[])
        quoted=inv.tidy_searches(['search for "Hometown Gems 9×12 shared postcard slot price $375" source'],set(),5)
        self.assertIn('Hometown',quoted[0]['phrase'])

    def test_adopt_retains_transaction_identity_for_existing_hypothesis(self):
        ledger = {'investigations': {'candidates': {'h': {'origin':'existing_ledger', 'payer':'buyer'}}, 'dossiers':{}, 'decisions':[]}}
        inv.adopt(ledger, {'h':{'payer':'different buyer','collector':'operator','value':'service','anchor':'brokerage_spread'}})
        c=ledger['investigations']['candidates']['h']
        self.assertEqual(c['payer'],'buyer')
        self.assertEqual(c['collector'],'operator')
        self.assertEqual(c['anchor'],'brokerage_spread')

    def test_reserved_capacity_prevents_starvation_even_when_model_selects_only_new(self):
        book = {'investigations': {'candidates': {
            'old': {'origin': 'existing_ledger', 'legacy_evidence_count': 12, 'legacy_missing_facets': []},
            **{f'new_{i}': {'price_page': f'https://example.com/{i}'} for i in range(12)}
        }, 'dossiers': {}, 'decisions': []}}
        def pick(*args):
            return {'chosen': [{'name': f'new_{i}'} for i in range(9)]}
        chosen = inv.choose(book, pick, 9)
        self.assertIn('old', chosen)
        self.assertEqual(len(chosen), 9)
        self.assertEqual(book['investigations']['decisions'][-1]['chosen'][0]['name'], 'old')

    def test_only_exact_retained_quotes_can_be_retyped_and_provenance_preserved(self):
        q='A completed contract cost $900 per unit and was paid on delivery.'
        evidence=[{'id':'old1','url':'https://example.com/price','quote':q,'retrieved_at':'2026-12-23T00:00:00Z'}]
        def ask(step, instruction, data, tokens):
            return {'findings':[
                {'claim_id':'old1','quote':q,'what':'buyer price','low':900,'high':900,'basis':'observed','unit':'USD per unit'},
                {'claim_id':'old1','quote':q,'what':'invented price','low':999,'high':999},
                {'claim_id':'missing','quote':q,'what':'missing','low':900,'high':900}
            ]}
        kept, refused = inv.extract_legacy(ask, evidence, 'example')
        self.assertEqual(len(kept),1)
        self.assertEqual(kept[0]['low'],900)
        self.assertEqual(kept[0]['legacy_claim_id'],'old1')
        self.assertEqual(kept[0]['retrieved_at'],evidence[0]['retrieved_at'])
        self.assertEqual(len(refused),2)

    def test_general_cost_model_refuses_omitted_categories(self):
        model={'direct_costs':'carrier_cost + marketing_cost','covers':{'fulfillment':['carrier_cost']}}
        self.assertIn('acquisition', inv.uncovered_general(model, []))

    def test_inherited_transaction_is_computed_from_saved_quotes_before_new_search(self):
        quotes = {'revenue': 'A buyer pays $900 for a completed shipment.',
                  'fulfillment': 'The carrier charges $500 for a completed shipment.',
                  'acquisition': 'The broker spends $50 per shipment acquiring customers.',
                  'payment': 'Collection costs amount to $20 per completed shipment.',
                  'overhead': 'The broker pays $40 overhead per completed shipment.',
                  'obligations': 'The compliance cost is $10 per completed shipment.'}
        amounts = dict(revenue=900, fulfillment=500, acquisition=50, payment=20, overhead=40, obligations=10)
        evidence = [{'id': n, 'url': 'https://example.com/' + n, 'quote': q, 'retrieved_at': '2026-12-23'} for n,q in quotes.items()]
        calls = []
        searches=[]
        class NoSearch:
            def search(self, request):
                searches.append(request)
                return []
        def ask(step, instruction, data, _):
            calls.append(step)
            if step == 'read':
                return {'findings': [{'claim_id':n, 'quote':q, 'what':n, 'low':amounts[n], 'high':amounts[n], 'basis':'observed'} for n,q in quotes.items()]}
            if step == 'frame':
                self.assertEqual(len(data['already_known']), 6)
                self.assertIn('ONE concrete transaction', instruction)
                return {'business':'freight broker', 'customer':'shipper', 'job':'one shipment', 'searches':[]}
            if step == 'model':
                ids = {f['what']:f['id'] for f in data['findings']}
                return {'unit':'one shipment','inputs':[{'name':n+'_amount','role':'revenue' if n=='revenue' else 'cost','low':a,'high':a,'finding_ids':[ids[n]]} for n,a in amounts.items()],
                        'revenue':'revenue_amount', 'direct_costs':' + '.join(n+'_amount' for n in inv.GENERAL_PARTS),
                        'covers':{n:[n+'_amount'] for n in inv.GENERAL_PARTS},'support':{},'next_searches':[]}
            if step == 'challenge':
                self.assertIsNone(data['overheads'])
                return {'errors':[], 'fatal':False}
            self.fail(step)
        d=inv.investigate({'name':'freight','origin':'existing_ledger'},[],ask,NoSearch(),str,
                          standing={'costs':{},'leads':{}},legacy={'evidence':evidence})
        self.assertEqual(calls,['read','frame','model','challenge'])
        self.assertTrue(searches and searches[0]['decision_target'].startswith('support_'))
        self.assertEqual(d['result']['middle'],280)
        self.assertEqual(d['legacy_reused_findings'],6)
        self.assertEqual(d['verdict'],'OPEN')  # numerical margin alone is not qualification
