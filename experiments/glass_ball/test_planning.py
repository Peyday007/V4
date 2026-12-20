"""Focused deterministic GB1 fixtures only; no market claim or hosted model proof."""
import json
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


    def test_failed_native_proposal_explores_decisions_without_promoting(self):
        # Numeric terms copied from the actual failed public model receipt.
        # The resulting alternatives are mathematical only, not market evidence.
        proposal=dict(A,mechanism='Subcontractor coordination',buyer='Manufacturing companies',offer='Coordination services for subcontractors',
                      acquisition='Contracting and onboarding subcontractors',fulfillment='Managing subcontractor schedules and tasks',
                      price=200,cost_per_sale=40,setup_cost=75,fee_rate=.15,reply_rate=.4,close_rate=.25,
                      setup_days=7,sales_days=12,collection_days=18,contacts_per_day=3,market_sales=8,capacity_per_day=2,
                      customer_prepay=True,evidence_ids=[])
        goal=dict(objective='Earn $1000 net cash',target=1000,cap=300,deadline_days=30,preproof_cap=50,starting_cash=300)
        r=map_mechanisms(goal,[proposal],{},excluded_affiliate)
        self.assertEqual(r['verdict'],'INFEASIBLE_IN_TESTED_SCENARIOS')
        self.assertIsNone(r['directions']['fastest_conditional'])
        c=r['candidates'][0]; self.assertEqual(c['scenarios']['base']['net_cash'],'0')
        d=c['decision_exploration']; b=d['original_backward_requirements']
        self.assertEqual(b['minimum_setup_budget_reduction'],'25')
        self.assertEqual(b['minimum_collection_days_reduction_for_any_sale'],7)
        self.assertEqual(b['minimum_settled_sales_at_original_price'],9)
        self.assertEqual(b['max_sales_under_total_cap_at_original_terms'],3)
        self.assertEqual(b['total_expense_excess_at_original_terms'],'405.00')
        self.assertEqual(b['market_sale_shortfall_at_original_price'],1)
        route=d['closest_target_reaching']; self.assertIsNotNone(route)
        self.assertEqual(route['status'],'MATHEMATICAL_ONLY_NOT_MARKET_SUPPORTED')
        self.assertEqual(set(x['variable'] for x in route['changes']),{'setup_cost','collection_days','price'})
        self.assertEqual(route['decision_values']['price'],'635.30')
        self.assertEqual(route['decision_values']['setup_cost'],'0')
        self.assertEqual(route['decision_values']['collection_days'],3)
        self.assertEqual(route['fixed_unverified_conditions']['reply_rate'],'0.4')
        self.assertEqual(route['fixed_unverified_conditions']['close_rate'],'0.25')
        self.assertEqual(route['fixed_unverified_conditions']['market_sales'],8)
        self.assertEqual(route['fixed_unverified_conditions']['cost_per_sale'],'40')
        self.assertGreaterEqual(D(route['reading']['net_cash']),1000)
        self.assertLessEqual(D(route['reading']['committed_spend']),300)
        self.assertLessEqual(route['reading']['first_target_day'],30)
        self.assertEqual(r['conditional_reconstruction']['closest_target_reaching_mechanism'],c['id'])
        self.assertEqual(d['evaluations'],45)
        self.assertEqual(r,map_mechanisms(goal,[proposal],{},excluded_affiliate))
        json.dumps(r)  # Must persist through the actual receipt.

    def test_no_invented_buyer_capacity_and_no_impossible_route(self):
        impossible=dict(A,market_sales=0)
        r=map_mechanisms(GOAL,[impossible],EVIDENCE,excluded_affiliate)
        self.assertEqual(r['verdict'],'INFEASIBLE_IN_TESTED_SCENARIOS')
        self.assertIsNone(r['candidates'][0]['decision_exploration']['closest_target_reaching'])
        self.assertIsNone(r['conditional_reconstruction']['closest_target_reaching_mechanism'])
        self.assertEqual(r['candidates'][0]['decision_exploration']['highest_tested_outcome']['reading']['settled_sales'],0)

    def test_native_unverified_majority_rates_and_wrong_offer_not_ranked(self):
        # Numeric assumptions copied from live run 50600646950; labels/offer as
        # emitted in the receipt. These are unverified model hypotheses.
        goal=dict(objective='Earn $1000 net cash',target=1000,cap=300,deadline_days=30,preproof_cap=50,starting_cash=300)
        match=dict(A,mechanism='Independent Customer-Paid Matchmaking',offer='Custom Marketing Services',
                   price=150,cost_per_sale=30,setup_cost=50,fee_rate=.05,reply_rate=.8,close_rate=.6,
                   setup_days=5,sales_days=10,collection_days=15,contacts_per_day=2,market_sales=10,capacity_per_day=1)
        logistics=dict(A,mechanism='Logistics/Service Brokerage',offer='Logo Design Services',
                       price=100,cost_per_sale=20,setup_cost=40,fee_rate=.02,reply_rate=.9,close_rate=.7,
                       setup_days=2,sales_days=5,collection_days=7,contacts_per_day=1,market_sales=5,capacity_per_day=1)
        r=map_mechanisms(goal,[match,logistics],EVIDENCE,excluded_affiliate)
        self.assertEqual(len(r['candidates']),2)
        self.assertEqual(r['commercial_verdict'],'NO_COMMERCIALLY_SUPPORTED_PLAN')
        self.assertTrue(all(v is None for v in r['directions'].values()))
        self.assertTrue(all(v is None for v in r['commercial_directions'].values()))
        self.assertIsNone(r['conditional_reconstruction']['closest_target_reaching_mechanism'])
        byname={c['mechanism']:c for c in r['candidates']}
        m=byname[match['mechanism']]; l=byname[logistics['mechanism']]
        self.assertEqual(m['scenarios']['base']['net_cash'],'-50.00')
        self.assertEqual(l['scenarios']['base']['net_cash'],'350.00')
        self.assertEqual(set(x['code'] for x in l['commercial_review']['flags']),{'UNVERIFIED_MAJORITY_REPLY','UNVERIFIED_MAJORITY_CLOSE','MECHANISM_OFFER_MISMATCH'})
        self.assertEqual(set(x['code'] for x in m['commercial_review']['flags']),{'UNVERIFIED_MAJORITY_REPLY','UNVERIFIED_MAJORITY_CLOSE'})
        self.assertFalse(m['commercial_review']['conditional_rank_eligible'])
        self.assertFalse(m['commercial_review']['commercially_supported'])
        review=m['commercial_review']['conversion_requirements']
        self.assertEqual(review['minimum_required_settled_sales'],10)
        self.assertEqual(review['maximum_modelled_contacts_before_deadline'],2)
        self.assertEqual(review['required_paid_sales_per_contact_lower_bound'],'5')
        self.assertFalse(review['possible_even_at_full_conversion'])
        self.assertEqual(review['zero_conversion_sensitivity']['settled_sales'],0)
        route=l['decision_exploration']['closest_target_reaching']
        self.assertIsNotNone(route)
        self.assertEqual(route['conversion_transfer_status'],'INVALIDATED_BY_PRICE_CHANGE_REQUIRES_NEW_MATCHED_COHORT')
        self.assertEqual(route['conversion_requirements']['validation_gate']['price'],route['decision_values']['price'])
        self.assertTrue(route['reading']['meets_target'])  # mathematical only
        self.assertEqual(route['status'],'MATHEMATICAL_ONLY_NOT_MARKET_SUPPORTED')
        self.assertFalse(l['commercial_review']['commercially_supported'])


    def test_conditional_rank_is_not_commercial_evidence(self):
        r=map_mechanisms(GOAL,[A],EVIDENCE,excluded_affiliate)
        x=r['candidates'][0]
        self.assertTrue(x['commercial_review']['conditional_rank_eligible'])
        self.assertFalse(x['commercial_review']['commercially_supported'])
        self.assertEqual(r['directions']['fastest_conditional'],x['id'])
        self.assertIsNone(r['commercial_directions']['fastest_supported'])
        self.assertEqual(x['commercial_review']['conversion_requirements']['rate_provenance'],'MODEL_ASSUMPTION_NOT_OBSERVED')
        self.assertEqual(x['commercial_review']['conversion_requirements']['assumption_range_tested']['lower'],'0')
        self.assertTrue(x['commercial_review']['conversion_requirements']['assumption_range_tested']['upper_is_model_assumption'])

if __name__=='__main__':
    unittest.main()
