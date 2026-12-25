import copy
import unittest

import commercial_screen as cs
import investigation as inv
import research_preflight as pre


def book(candidates, dossiers=None):
    return {'investigations': {'candidates':candidates, 'dossiers':dossiers or {},'decisions':[]}}


class CommercialScreen(unittest.TestCase):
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
