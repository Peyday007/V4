"""Controlled finite service-cohort contract; real periodic dossiers stay unresolved."""
import copy
from decimal import Decimal as D
import json
import os
from pathlib import Path
import unittest
from goal2_captured_dossiers import historical_dossier

from plan_integration import source_term_manifest, fingerprint
from test_acquisition_cash import terms
from test_plan_integration import fixture, invoke
from test_structural import GOAL

SCOPE="ONE_DISTINCT_COHORT_VOLUNTARY_RENEWALS_POST_ACCEPTANCE_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO"
def proposal(**changes):
    p=terms(2, setup_cost=10, setup_days=0, sales_days=1, collection_days=2,
            contacts_per_day=3, reply_rate=.5, close_rate=1, market_sales=10,
            capacity_per_day=3, fee_rate=.05)
    p['recurring_contract']={'scope':SCOPE,'acquisition_days':2,'periods':[
        {'id':'initial','commit_day':3,'acceptance_lag_days':1,'renewal_fraction':None},
        {'id':'renew1','commit_day':8,'acceptance_lag_days':1,'renewal_fraction':.67},
        {'id':'renew2','commit_day':13,'acceptance_lag_days':1,'renewal_fraction':.5}]}
    p.update(changes);return p

def goal(**changes):
    return dict(GOAL, target=400,cap=300,starting_cash=100,preproof_cap=100,
                deadline_days=17)|changes

def audit(p=None,g=None):
    return invoke(fixture()[0],[proposal() if p is None else p],goal() if g is None else g)['proposals'][0]

class RecurringCash(unittest.TestCase):
    def test_single_cohort_charged_once_and_periods_clear_after_delivery(self):
        a=audit();r=a['conditional_recurring_audit']
        strict=r['no_proof_release']; modeled=r['if_independent_proof_and_authorization_after_first_clearance']
        self.assertEqual(strict['settled_service_units'],3)
        self.assertFalse(strict['meets_target'])
        self.assertEqual(modeled['unique_initial_buyers'],3)
        self.assertEqual(modeled['contacts_modelled'],6)
        self.assertEqual(D(modeled['acquisition_spend']),12)
        self.assertEqual([x['committed_units'] for x in modeled['periods']],[3,2,1])
        self.assertEqual([x['clearance_day'] for x in modeled['periods']],[6,11,16])
        self.assertEqual(modeled['settled_service_units'],6)
        self.assertEqual(D(modeled['collected_cash']),600)
        self.assertEqual(D(modeled['total_spend']),172)
        self.assertEqual(D(modeled['net_cash']),428)
        self.assertTrue(modeled['meets_target'])
        self.assertEqual(modeled['first_target_day'],16)
        self.assertEqual(a['conditional_operating_plan']['status'],'HYPOTHETICAL_RENEWAL_PROOF_APPROVAL_NEEDED')
        self.assertFalse(a['execution_authorized'])
        self.assertFalse(a['commercially_supported'])
        e=modeled['events']
        self.assertEqual([x['day'] for x in e if x['action']=='ACQUIRE_CONTACTS'],[0,1])
        self.assertEqual([x['day'] for x in e if x['action']=='ACCEPT_SERVICE'],[4,9,14])
        self.assertEqual([x['day'] for x in e if x['action']=='CLEAR_PERIOD'],[6,11,16])
        self.assertEqual(sum(D(x['receipt_delta']) for x in e),600)
        self.assertEqual(sum(D(x['spend_delta']) for x in e),172)
        self.assertEqual(sum(D(x['commitment_delta']) for x in e),172)
        self.assertTrue(all(D(x['available_cash_after_standing_reserve'])>=0 for x in e))
    def test_zero_renewal_and_zero_conversion_are_not_recurring_revenue(self):
        r=audit()['conditional_recurring_audit']
        n=r['no_renewal_sensitivity'];z=r['zero_conversion_no_release']
        self.assertEqual(n['settled_service_units'],3)
        self.assertEqual(D(n['net_cash']),203)
        self.assertFalse(n['meets_target'])
        self.assertEqual(z['unique_initial_buyers'],0)
        self.assertEqual(z['settled_service_units'],0)
        self.assertEqual(D(z['net_cash']),-22)
        self.assertEqual(D(z['acquisition_spend']),12)
    def test_held_receipt_is_not_cash_and_pending_fee_stays_committed(self):
        r=audit(g=goal(deadline_days=15))['conditional_recurring_audit']['if_independent_proof_and_authorization_after_first_clearance']
        self.assertEqual(r['accepted_service_units'],6)
        self.assertEqual(r['settled_service_units'],5)
        self.assertEqual(D(r['earned_but_unpaid_cash']),100)
        self.assertEqual(D(r['unpaid_committed_expense']),5)
        self.assertEqual(D(r['net_cash_after_pending_expense']),328)
        self.assertFalse(r['meets_target'])
    def test_explicit_contract_invalid_if_overlap_or_extra_unmodelled_obligations(self):
        bad=[]
        p=proposal();p['recurring_contract']['periods'][1]['commit_day']=5;bad.append(p)
        p=proposal();p['recurring_contract']['periods'][1]['id']='initial';bad.append(p)
        p=proposal();p['recurring_contract']['periods'][0]['renewal_fraction']=1;bad.append(p)
        p=proposal();p['recurring_contract']['periods'][2]['renewal_fraction']=1.01;bad.append(p)
        p=proposal();p['recurring_contract']['periods'][0]['refund_rate']=.2;bad.append(p)
        p=proposal(customer_prepay=True);bad.append(p)
        p=proposal();p.pop('acquisition_cost_per_contact');p.pop('acquisition_cost_scope');bad.append(p)
        p=proposal();p['recurring_contract']['scope']='AUTO_RENEWAL';bad.append(p)
        p=proposal();p['recurring_contract']['periods'][0]['commit_day']=1;bad.append(p)
        p=proposal();p['recurring_contract']['periods'][2]['acceptance_lag_days']=10;bad.append(p)
        p=proposal();p['batch_contract']={};bad.append(p)
        for raw in bad:
            result=audit(raw)
            self.assertEqual(result['verdict'],'INVALID',raw)
            self.assertNotIn('conditional_recurring_audit',result)
    def test_capacity_and_preproof_cash_constrain_initial_and_renewals(self):
        r=audit(proposal(capacity_per_day=2),goal(preproof_cap=90,starting_cash=61))['conditional_recurring_audit']
        m=r['if_independent_proof_and_authorization_after_first_clearance']
        self.assertEqual([x['committed_units'] for x in m['periods']],[1,0,0])
        self.assertEqual(m['contacts_modelled'],6)
        self.assertEqual(D(m['net_cash']),53)
        self.assertFalse(m['meets_target'])
        # no assumption that future payment funds the initial commitment
        self.assertTrue(all(D(x['available_cash_after_standing_reserve'])>=0 for x in m['events']))
    def test_standing_commitment_and_full_preproof_reserve_apply_to_all_periods(self):
        from test_standing_cash import schedule
        p=proposal(standing_cost_contract=schedule(('standing',15,20)))
        a=audit(p,goal(preproof_cap=300,starting_cash=100,target=410))
        r=a['conditional_recurring_audit']['no_proof_release']
        self.assertEqual(D(r['standing_cost_spend']),20)
        # Initial cohort can only commit two units: $100 - $22 - $20 = $58;
        # two renewals at 67% then 50% floor to one then zero.
        self.assertEqual([x['committed_units'] for x in r['periods']],[2,1,0])
        self.assertEqual(D(r['net_cash']),183)
        self.assertFalse(r['meets_target'])
        self.assertTrue(all(D(e['available_cash_after_standing_reserve'])>=0 for e in r['events']))
        self.assertEqual(sum(D(e['commitment_delta']) for e in r['events']),D(r['committed_spend']))
    def test_final_schedule_does_not_truncate_when_early_target_hit(self):
        r=audit(g=goal(preproof_cap=300,starting_cash=300,target=100))['conditional_recurring_audit']['no_proof_release']
        self.assertEqual(r['settled_service_units'],6)
        self.assertEqual(D(r['net_cash']),428)
        self.assertEqual(r['first_target_day'],6)
        self.assertTrue(r['meets_target'])
    def test_legacy_mechanism_path_does_not_flatten_periodic_contract(self):
        from planning import map_mechanisms
        r=map_mechanisms(goal(),[proposal()],{},lambda *_:False)
        self.assertEqual(r['candidates'],[])
        self.assertIn('explicit structural cohort audit',r['rejected'][0]['reason'])
    def test_exact_review_request_is_translation_only_and_revisions_change_digest(self):
        state,packet,p=fixture()
        p.update({k:v for k,v in proposal().items() if k not in ('mechanism','buyer','offer','acquisition','fulfillment')})
        a=invoke(state,[p],goal())['proposals'][0]
        b=a['gb2_binding'];r=b['source_to_local_translation_request']
        self.assertEqual(b['numeric_reconciliation']['status'],'TRANSLATION_REQUIRED')
        self.assertEqual(r['candidate_packet'],packet)
        self.assertEqual(r['local_plan_audit']['conditional_recurring_audit'],a['conditional_recurring_audit'])
        self.assertEqual(r['local_terms']['recurring_contract.periods']['proposed_value'][0]['id'],'initial')
        self.assertNotIn('objective_fit_review_request',b)
        self.assertFalse(r['execution_authorized'])
        changed=copy.deepcopy(p);changed['recurring_contract']['periods'][2]['renewal_fraction']=0
        n=invoke(state,[changed],goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotEqual(n['fingerprint'],r['fingerprint'])
        self.assertEqual(r['fingerprint'],fingerprint({k:v for k,v in r.items() if k!='fingerprint'}))
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_actual_periodic_dossiers_have_no_price_or_renewal_receipt(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        docs=json.loads(path.read_text())['investigations']['dossiers']
        for name,price in [('emergency_generator_monthly_test','rev'),('boiler_annual_safety_inspection','rev_price')]:
            d=historical_dossier(docs,name);m=source_term_manifest(d['model'],d['result'],d['findings'])
            self.assertIsNone(m['terms'][price]['computed_range'])
            self.assertFalse(m['local_translation_verified'])
            self.assertFalse(d['model']['support']['demand']['established'])
            self.assertFalse(d['model']['support']['cash_timing']['established'])
            self.assertNotIn('renewal_fraction',m['terms'])
        state,_,p=fixture();p.update(recurring_contract=proposal()['recurring_contract'],
            acquisition_cost_per_contact=2,acquisition_cost_scope=proposal()['acquisition_cost_scope'],
            setup_days=0,sales_days=1,collection_days=2)
        a=invoke(path,[p],goal())
        self.assertEqual(a['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertFalse(a['execution_authorized'])
