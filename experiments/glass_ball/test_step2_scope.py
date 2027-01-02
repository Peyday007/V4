import json
import unittest
from pathlib import Path
import baseline
import runtime
import research_preflight as pf

class ScopeTests(unittest.TestCase):
    def test_navigation_does_not_supply_a_price(self):
        row = dict(business_model='wholesale_product_distribution',mechanism='service_unit_economics')
        quote = "BJ's Wholesale Club - Wholesale Low Prices from Leading Brands Enable Accessibility How are you shopping today?"
        claim = dict(quote=quote, statement=quote, url="https://www.bjs.com/home/index.html",
                     intelligence_status='money_knowledge',semantic_review=dict(dimension='pricing_margin',supported=True,relevant=True))
        with self.assertRaises(ValueError):
            baseline.money_preflight(claim)
        self.assertFalse(runtime.candidate_facet_matches(row,claim))
        self.assertFalse(runtime.accepted_reference(claim))
        claim['quote']=claim['statement']='We charge $20 per completed order for wholesale delivery.'
        self.assertTrue(runtime.candidate_facet_matches(row,claim))
        self.assertTrue(runtime.accepted_reference(claim))

    def test_exact_mapping_only(self):
        name = 'pet_care_booking'
        state = {'investigations':{'candidates':{name:{'origin':'existing_ledger'}},'dossiers':{}},
                 'commercial_model_maps':{name:{'status':'RESEARCH_INCOMPLETE'}}}
        self.assertFalse(pf.prepare_plan(state)['queries'])
        source = next(x for x in json.loads(Path('research-tick.json').read_text())['sources']
                      if x.get('business_model')==name and x['mechanism']=='service_unit_economics')
        cycle = {'source_url':source['url'],'research_question':'Different payer?'}
        state['cycles'] = [cycle]
        self.assertFalse(pf.prepare_plan(state)['queries'])
        cycle['research_question']=source['question']
        before=pf.fingerprint(state)
        result=pf.prepare_plan(state)
        self.assertEqual(result['queries'][0]['to_learn'], source['question'])
        self.assertTrue(result['candidates'][0]['free_anchor_only'])
        self.assertFalse(result['candidates'][0]['retained_findings'])
        self.assertFalse(pf.inv.priced(state['investigations']['candidates'][name], []))
        self.assertEqual(pf.fingerprint(state),before)
        self.assertEqual(result['decision_evidence_readiness'],'NOT_VERIFIED')

    def test_every_saved_id_is_accounted_for(self):
        state=json.loads(Path('public-research-state.json').read_text())
        plan=pf.prepare_plan(state)
        routed={c['name'] for c in plan['candidates']}
        deferred=set(plan.get('anchor_deferrals',{}))
        held=set(plan.get('candidate_holds',{}))
        self.assertEqual(len(routed)+len(deferred)+len(held),len(plan['commercial_screening']))
        self.assertEqual(routed|deferred|held,set(state['investigations']['candidates']))
        if plan['ledger_fingerprint']==self.original_fingerprint:
            free={c['name'] for c in plan['candidates'] if c.get('free_anchor_only')}
            self.assertEqual(len(free),12)
            self.assertTrue(free <= {n for q in plan['queries'][:36] for n in q['candidates']})
            self.assertEqual(plan['candidate_holds']['access_control_system_install'],'buyer_scope_unresolved')
    original_fingerprint='6b952f84802f4d80002956510cd4b4029e3d41ce3a98053ccbd14796c38deea2'
