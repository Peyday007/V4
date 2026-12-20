"""Focused deterministic GB1 fixtures only; no market claim or hosted model proof."""
import unittest
from decimal import Decimal as D
from baseline import run, excluded_affiliate
from planning import map_mechanisms

GOAL=dict(objective='Collect $1000 customer payments',target=1000,cap=300,deadline_days=20,preproof_cap=50,starting_cash=100)
EVIDENCE={'cash':dict(url='https://example.org',statement='Settlement example',quote='Cleared payments',value=None),
          'ban':dict(url='https://example.org/affiliate-program',statement='Affiliate payment',quote='fee',value=50)}
A=dict(mechanism='Independent logistics coordination',buyer='households moving locally',offer='fixed coordination fee',
       acquisition='direct outreach',fulfillment='authorized suppliers',price=200,cost_per_sale=20,setup_cost=0,fee_rate=.03,
       reply_rate=.2,close_rate=.5,setup_days=1,sales_days=1,collection_days=2,contacts_per_day=20,market_sales=100,
       capacity_per_day=2,customer_prepay=True,evidence_ids=['cash'])
B=dict(A,mechanism='On-demand direct matchmaking',offer='matchmaking fee',collection_days=5,customer_prepay=False)


class PlanningTest(unittest.TestCase):
    def test_compares_distinct_mechanisms_and_cash(self):
        r=map_mechanisms(GOAL,[A,B,dict(A,mechanism='Affiliate referral program'),dict(A,mechanism='Different broker',evidence_ids=['ban']),A],EVIDENCE,excluded_affiliate)
        self.assertEqual(len(r['candidates']),2)
        self.assertEqual(len(r['rejected']),3)
        self.assertEqual(r['directions']['fastest_conditional'],r['candidates'][0]['id'])
        self.assertEqual(r['candidates'][0]['mechanism'],A['mechanism'])
        self.assertEqual(r['verdict'],'NEEDS_EVIDENCE')
        for x in r['candidates']:
            self.assertTrue(x['missing'])
            self.assertEqual(x['actions'][0]['day'],0)
            for z in x['scenarios'].values():
                self.assertLessEqual(D(z['total_spend']),300)
                self.assertLessEqual(D(z['committed_spend']),300)
                self.assertEqual(D(z['collected_cash'])-D(z['total_spend']),D(z['net_cash']))
                self.assertLessEqual(D(z['collected_cash']),D(z['booked_revenue']))

    def test_deadline_and_preproof(self):
        r=map_mechanisms(dict(GOAL,deadline_days=2),[A,B],EVIDENCE,excluded_affiliate)
        self.assertEqual(r['verdict'],'INFEASIBLE_IN_TESTED_SCENARIOS')
        r=map_mechanisms(dict(GOAL,preproof_cap=0),[dict(B,setup_cost=1),B],EVIDENCE,excluded_affiliate)
        self.assertTrue(all(x['scenarios']['base']['collected_cash']=='0' for x in r['candidates']))
        self.assertIsNone(r['directions']['fastest_conditional'])

    def test_goal_basis_and_retention(self):
        g=dict(GOAL,objective='Make $1000 net operating profit')
        state={'claims':dict(EVIDENCE),'cycles':[]}
        receipt=run(state,{'id':'goal','retrieved_at':'test','claims':[],'mechanism_goal':g,'mechanisms':[A,B]})
        self.assertEqual(receipt['planning_map']['target_kind'],'net_cash')
        self.assertEqual(receipt['planning_map'],state['cycles'][-1]['planning_map'])
        self.assertEqual(state['claims'],EVIDENCE)
        self.assertEqual(map_mechanisms(dict(g,objective='Company affiliate program'),[A],EVIDENCE,excluded_affiliate)['verdict'],'OUT_OF_SCOPE')

if __name__=='__main__':
    unittest.main()
