import copy
import unittest

import commercial_screen as cs
import investigation as inv
import research_preflight as pre


def book(candidates, dossiers=None):
    return {'investigations': {'candidates':candidates, 'dossiers':dossiers or {},'decisions':[]}}


class CommercialScreen(unittest.TestCase):
    def test_explicit_probe_avoids_full_retained_screen(self):
        from unittest.mock import patch
        c={'name':'equipment','value':'platform resale','biggest_doubt':'platform permissions'}
        d=[{'findings':[{'id':'p','url':'https://example.com/terms','quote':'Terms of use for resellers.'}]}]
        with patch.object(cs,'assessment',side_effect=AssertionError('eager full screen')):
            q=cs.priority_probe(c,d,set())
        self.assertEqual(q['decision_target'],'dimension_platform_permissions')
        self.assertEqual(cs.assessment(c,d)['dimensions']['platform_permissions']['finding_count'],1)

    def test_context_probe_preserves_exact_last_pointer_and_explicit_conflict(self):
        from unittest.mock import patch
        c={'name':'equipment','value':'marketplace'}
        ptr={'id':'p','url':'https://example.com/terms','quote':'Terms of use for resellers.'}
        other=dict(ptr,quote='Unrelated delivery schedule.')
        with patch.object(cs,'assessment',side_effect=AssertionError('eager full screen')):
            self.assertIsNone(cs.priority_probe(c,[{'findings':[ptr]}],set()))
            self.assertIsNone(cs.priority_probe(c,[{'findings':[dict(other,commercial_dimensions=['platform_permissions'])]}],set()))
            q=cs.priority_probe(c,[{'findings':[ptr]},{'findings':[other]}],set())
            self.assertEqual(q['decision_target'],'dimension_platform_permissions')
            self.assertIsNone(cs.priority_probe(c,[{'findings':[other]},{'findings':[ptr]}],set()))
            self.assertEqual(cs.priority_probe(dict(c,biggest_doubt='platform permissions'),[{'findings':[ptr]}],set())['decision_target'],
                             'dimension_platform_permissions')
            self.assertIsNone(cs.priority_probe(c,[{'findings':[ptr],'rounds':[{'searches':[q]}]}],set()))

    def test_inventory_reuses_only_exact_lexical_text_not_identity_or_tags(self):
        from unittest.mock import patch,Mock
        shared={'url':'https://example.com/terms','quote':'Actual paid orders and a supplier delivery schedule.','scope':'Exact text'}
        a=dict(shared,id='a',commercial_dimensions=['liability'])
        b=dict(shared,id='b',commercial_dimensions=['capacity'])
        data=book({'one':{'value':'service'},'two':{'value':'service'}},
                  {'one':[{'findings':[a]}],'two':[{'findings':[b]}]})['investigations']
        wrapped={k:Mock(wraps=v) for k,v in cs._MATCH.items()}
        with patch.object(cs,'_MATCH',wrapped):
            inventory=cs.inventory(data)
            self.assertEqual(sum(v.search.call_count for v in wrapped.values()),len(cs.KEYS))
            self.assertEqual(inventory['one']['dimensions']['paid_demand']['finding_ids'],['a'])
            self.assertEqual(inventory['two']['dimensions']['paid_demand']['finding_ids'],['b'])
            self.assertEqual(inventory['one']['dimensions']['liability']['finding_ids'],['a'])
            self.assertEqual(inventory['two']['dimensions']['liability']['finding_ids'],[])
            self.assertEqual(inventory['two']['dimensions']['capacity']['finding_ids'],['b'])
            b['quote']='Unrelated text.'
            revised=cs.inventory(data)
            self.assertEqual(revised['two']['dimensions']['paid_demand']['finding_ids'],[])
            self.assertEqual(revised['one']['dimensions']['paid_demand']['finding_ids'],['a'])
            self.assertEqual(sum(v.search.call_count for v in wrapped.values()),3*len(cs.KEYS))

    def test_probe_only_needs_actionable_signals_not_full_attention(self):
        from unittest.mock import patch
        candidate={'name':'platform_service','value':'marketplace','biggest_doubt':'supplier authorization'}
        attention,actionable=cs.attention_signals(candidate,[])
        self.assertIn('platform_reliability',attention)
        self.assertNotIn('platform_reliability',actionable)
        original=cs.priority_probe(candidate,[],set())
        with patch.object(cs,'attention_signals',side_effect=AssertionError('unneeded full context')):
            self.assertEqual(cs.priority_probe(candidate,[],set()),original)

    def test_complete_inventory_includes_even_unpriced_and_historical_rejection(self):
        candidates={'unpriced':{'business':'Unverified idea'},
                    'historical':{'origin':'existing_ledger','payer':'buyer','value':'service'}}
        state=book(candidates,{'historical':[{'verdict':'ABANDONED','reason':'old verdict','findings':[]}]})
        before=copy.deepcopy(state)
        plan=pre.prepare_plan(state)
        self.assertEqual(state,before)
        self.assertEqual(len(set(cs.KEYS)),20)
        self.assertEqual(set(plan['commercial_screening']),set(candidates))
        for row in plan['commercial_screening'].values():
            self.assertEqual(set(row['dimensions']),set(cs.KEYS))
            self.assertTrue(all(x['status']=='UNKNOWN' for x in row['dimensions'].values()))
        self.assertEqual(plan['commercial_screening']['historical']['prior_verdict'],'ABANDONED')
        self.assertEqual(plan['commercial_dimension_policy']['revision'],cs.REVISION)

    def test_exact_source_pointer_not_pass_or_fatal_blocker(self):
        quote='Resale of the service requires prior written authorization from the platform.'
        tag={'quote':quote,'commercial_dimensions':['platform_permissions','not_a_dimension'],
             'low':None,'high':None}
        kept,refused=inv.admit([tag,dict(tag,quote='The platform authorizes any independent reseller without any conditions.')],
                               {'url':'https://example.com/terms','kind':'web'},quote)
        self.assertEqual(len(kept),1)
        self.assertEqual(len(refused),1)
        self.assertEqual(kept[0]['commercial_dimensions'],['platform_permissions'])
        row=cs.assessment({'name':'service_resale'},[{'findings':kept}])
        self.assertEqual(row['dimensions']['platform_permissions']['status'],'RETAINED_LEADS_REVIEW_REQUIRED')
        self.assertEqual(row['dimensions']['platform_permissions']['finding_ids'],[kept[0]['id']])
        self.assertEqual(row['dimensions']['unit_margin']['status'],'UNKNOWN')
        self.assertFalse(inv.decision_target_resolved('dimension_platform_permissions',{}, {},kept,{}))

    def test_explicit_permission_risk_gets_one_bounded_probe_before_economics(self):
        candidate={'name':'platform_resale','origin':'existing_ledger','payer':'businesses','value':'resell the platform service'}
        first=inv.prior_decision_query(candidate,[])
        self.assertEqual(first['decision_target'],'dimension_platform_permissions')
        self.assertNotEqual(inv.prior_decision_query(candidate,[],done={(first['kind'],first['phrase'].lower())}),first)
        self.assertIsNone(cs.priority_probe(candidate,[{'rounds':[{'searches':[first]}]}],set()))
        plan=pre.prepare_plan(book({'platform_resale':candidate}))
        self.assertIn(first['decision_target'],[q.get('decision_target') for q in plan['queries']])
        self.assertIn('platform_permissions',plan['commercial_screening']['platform_resale']['material_attention'])

    def test_other_platform_risks_are_attention_not_twenty_fresh_queries(self):
        candidate={'name':'online_service','value':'Independent platform service'}
        row=cs.assessment(candidate)
        self.assertIn('platform_reliability',row['material_attention'])
        self.assertIn('dependency_concentration',row['material_attention'])
        self.assertIsNone(cs.priority_probe(candidate,[],set()))
        self.assertTrue(all(x['status']=='UNKNOWN' for x in row['dimensions'].values()))

    def test_every_dimension_can_drive_a_bounded_material_question(self):
        doubts={
            'entry_capital':'working capital requirements',
            'unit_margin':'matched buyer price',
            'operating_costs':'hidden costs',
            'acquisition_cost':'acquisition cost',
            'cash_timing':'cash timing',
            'paid_demand':'verified paid orders',
            'competition':'cheaper alternatives',
            'customer_access':'reach decision makers',
            'repeat_purchases':'renewal',
            'fulfillment':'acceptance criteria',
            'supplier_access':'authorized dealer',
            'operational_complexity':'required skills',
            'capacity':'throughput',
            'platform_reliability':'account suspension',
            'platform_permissions':'platform permissions',
            'dependency_concentration':'single point of failure',
            'legality':'license required',
            'liability':'insurance coverage',
            'refunds_disputes':'chargeback',
            'operational_failure':'failure scenario',
        }
        self.assertEqual(set(doubts),set(cs.KEYS))
        for dim,doubt in doubts.items():
            with self.subTest(dimension=dim):
                candidate={'name':'specific_service','origin':'existing_ledger','payer':'business','value':'specific service','biggest_doubt':doubt}
                q=cs.priority_probe(candidate,[],set())
                self.assertEqual(q['decision_target'],'dimension_'+dim)
                self.assertLessEqual(len(q['phrase']),80)
                self.assertIn(dim,cs.assessment(candidate)['material_attention'])
                plan=pre.prepare_plan(book({'specific_service':candidate}))
                self.assertEqual([r['decision_target'] for r in plan['queries'] if r.get('decision_target','').startswith('dimension_')],['dimension_'+dim])

    def test_real_named_marketplace_and_supplier_uncertainty_are_actionable(self):
        # Representative retained ledger shapes, not claims that an operator
        # is authorized, that a license is required or the opportunity viable.
        platform={'name':'equipment_rental_intermediation','origin':'existing_ledger','legacy_evidence_count':4}
        d={'economic_profile':'transaction_specific','verdict':'PARKED','reason':'no operator economics yet','frame':{'business':'ShareGrid equipment rental marketplace','customer':'Photographer','job':'camera kit rental'},'findings':[]}
        plan=pre.prepare_plan(book({platform['name']:platform},{platform['name']:[d]}))
        q=plan['queries'][0]
        self.assertEqual(q['decision_target'],'dimension_platform_permissions')
        self.assertIn('ShareGrid',q['phrase'])
        self.assertEqual(inv.choose(book({platform['name']:platform},{platform['name']:[d]}),lambda *args:{'chosen':[]},1),[platform['name']])
        supplier={'name':'leafguard_gutter_installation','business':'licensed installers subcontracted','biggest_doubt':'Securing a reliable supplier for leaf-guard gutters and meeting local licensing requirements'}
        q=cs.priority_probe(supplier,[],set())
        self.assertEqual(q['decision_target'],'dimension_supplier_access')
        self.assertIn('leafguard',q['phrase'])
        legal={'name':'siding_repair','business':'a subcontracted licensed siding contractor','biggest_doubt':'Whether a non-licensed broker can legally arrange siding repairs and collect a markup'}
        self.assertEqual(cs.priority_probe(legal,[],set())['decision_target'],'dimension_legality')

    def test_bounded_mixed_queue_and_no_historical_rejection_override(self):
        candidates={}
        for i in range(9):
            candidates[f'risk_{i}']={'origin':'existing_ledger','payer':'business','value':'platform resale','biggest_doubt':'platform permissions'}
            candidates[f'ordinary_{i}']={'origin':'existing_ledger','payer':'business','value':'specific service'}
        state=book(candidates)
        plan=pre.prepare_plan(state)
        first=plan['queries'][:9]
        self.assertEqual(sum(q.get('decision_target','').startswith('dimension_') for q in first),3)
        self.assertTrue(all(sum(q.get('decision_target','').startswith('dimension_') for q in c['queries'])<=1 for c in plan['candidates']))
        # Missing risk evidence must never reverse a valid historic rejection.
        c=dict(candidates['risk_0'],name='risk_0')
        d={'verdict':'ABANDONED','economic_profile':'transaction_specific','reason':'evidenced blocker','findings':[]}
        self.assertIsNone(inv.prior_decision_query(c,[d]))

    def test_dimension_search_executes_before_economics_with_legacy_evidence(self):
        from unittest.mock import patch
        c={'name':'platform_resale','origin':'existing_ledger','payer':'businesses','value':'resell platform service'}
        quote='A buyer pays $100 for a completed transaction.'
        finding={'id':'retained1','url':'https://example.com/a','quote':quote,'source_kind':'web','what':'price','low':100,'high':100}
        asked=[]
        class Offline:
            def search(self, q):
                asked.append(q)
                return []
        def ask(step, prompt, packet, limit):
            if step=='read':
                return {'findings':[{'claim_id':'old1','what':'price','quote':quote,'low':100,'high':100,'basis':'observed'}]}
            if step=='frame':
                return {'business':'platform resale','customer':'businesses','job':'one resale','searches':[]}
            return {}
        # Force the exact old overwrite branch: a valid legacy quote initiates
        # economic modeling, and arithmetic then proposes a different question.
        economic={'kind':'web','phrase':'ordinary transaction price','to_learn':'price','decision_target':'published_price'}
        with patch.object(inv,'decision_query',return_value=economic):
            inv.investigate(c,[],ask,Offline(),str,legacy={'evidence':[{'id':'old1','url':'https://example.com/a','quote':quote}]},max_rounds=1)
        self.assertTrue(asked)
        self.assertEqual(asked[0]['decision_target'],'dimension_platform_permissions')

    def test_chooser_automatically_gets_manifest_and_candidate_screen(self):
        state=book({'fresh':{'origin':'existing_ledger','payer':'owner','value':'vacant apartment cleaning'},
                    'unpriced':{'business':'not yet priced'}})
        calls=[]
        def fake_ask(step,prompt,packet,limit):
            calls.append((step,prompt,packet))
            return {'chosen':[{'name':'fresh','why_now':'concrete job','what_would_change_the_decision':'matched quote'}],'passed_over':[]}
        self.assertEqual(inv.choose(state,fake_ask,1),['fresh'])
        self.assertEqual(len(calls),1)
        step,prompt,packet=calls[0]
        self.assertEqual(step,'choose')
        self.assertEqual(set(packet['commercial_dimension_policy']['dimensions']),set(cs.KEYS))
        self.assertEqual(packet['candidates'][0]['commercial_screen']['revision'],cs.REVISION)
        self.assertIn('unknowns that could change the decision',prompt)
        self.assertEqual(set(state['investigations']['commercial_screening']['candidates']),{'fresh','unpriced'})
        self.assertEqual(state['investigations']['dossiers'],{})

if __name__=='__main__':
    unittest.main()
