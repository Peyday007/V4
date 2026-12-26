"""Controlled payer route + delivery + fixed cohort. No real buyer or evidence."""
import copy
import os
import unittest
from decimal import Decimal as D
from pathlib import Path
from planning import CONTACT_COST_SCOPE, DELIVERY_SCOPE, structural_guidance
from test_payer_route import DIRECT, BORNE, ADVANCE, proposal, goal
from test_fixed_pilot_design import design
from test_plan_integration import fixture, invoke

def p(route=ADVANCE, *, pilot=True, lag=5, **kw):
    r=proposal(route,price=20,cost_per_sale=2,setup_cost=0,contacts_per_day=5,
               capacity_per_day=5,market_sales=100,reply_rate=.5,close_rate=.8,
               collection_days=2,acquisition_cost_scope=CONTACT_COST_SCOPE,
               acquisition_cost_per_contact=1,
               delivery_contract={'scope':DELIVERY_SCOPE,'acceptance_lag_days':1,
                 'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':2})
    if route==ADVANCE:r['payer_route_contract']['reimbursement_lag_days']=lag
    if pilot:r['pilot_design_contract']=design(max_committed_expense='112.50')
    r.update(kw);return r

def g(**kw):return goal(target=150,starting_cash=1000,cap=1000,preproof_cap='112.50',deadline_days=20)|kw
def audit(raw=None,goal0=None):
    return structural_guidance(goal0 or g(),[raw or p()],{},lambda *a:False)['proposals'][0]
def get(raw=None,goal0=None):
    a=audit(raw,goal0)
    return a['conditional_payer_route_audit']
def fixed(raw=None,goal0=None):
    return get(raw,goal0)['fixed_pilot_design_audit']

class FixedPayerRoute(unittest.TestCase):
    def test_joint_delivery_no_early_earned_fee_or_reimbursement(self):
        a=get(p(pilot=False,lag=5,market_sales=1),g(target=20))
        r=a['no_proof_release'];self.assertEqual(r['accepted_service_units'],1)
        events=r['cash_events']
        book=next(x for x in events if x['action']=='BOOK')
        accept=next(x for x in events if x['action']=='ACCEPT_SERVICE')
        fee=next(x for x in events if x['action']=='CLEAR')
        principal=next(x for x in events if x['action']=='CLEAR_VENDOR_REIMBURSEMENT')
        self.assertEqual((book['day'],accept['day'],fee['day'],principal['day']),(0,1,2,5))
        self.assertEqual(D(book['spend_delta']),D('10.25'))
        self.assertEqual(D(book['vendor_payment_delta']),D('8.25'))
        self.assertEqual(D(fee['receipt_delta']),20)
        self.assertEqual(D(principal['receipt_delta']),0)
        self.assertEqual(D(principal['principal_reimbursement_delta']),D('8.25'))
        self.assertEqual(D(r['net_cash']),D(13)) # 5 attempted contacts, 2 own unit cost
        self.assertFalse(r['meets_target'])
        self.assertFalse(a['execution_authorized'])

    def test_fixed_pilot_full_cost_cap_and_distinct_principal(self):
        v=fixed()
        self.assertTrue(v['fits'],v['failures'])
        self.assertEqual(D(v['maximum_all_outcome_commitment']),D('112.50'))
        self.assertEqual(D(v['zero_conversion_commitment']),10)
        self.assertEqual(v['last_adverse_clearance_day'],6)
        j=v['joined_threshold_path'];pilot=j['pilot']
        self.assertEqual(D(pilot['cleared_receipts']),160)
        self.assertEqual(D(pilot['cleared_vendor_principal']),66)
        self.assertEqual(D(pilot['committed_expense']),92)
        self.assertEqual(D(pilot['net_cash']),134)
        self.assertEqual(D(j['net_cash']),D(j['cleared_receipts'])+D(j['cleared_vendor_principal'])-D(j['committed_expense']))
        self.assertTrue(all(r['reconciliation_day']>=r['vendor_principal_clearance_day'] and r['reconciliation_day']>=r['adverse_clearance_day'] for r in j['scale_contact_schedule']))
        self.assertFalse(j['proof_released']);self.assertFalse(j['execution_authorized'])
        self.assertEqual(j['reimbursement_failure_at_pilot_review']['decision'],'STOP_NEW_COMMITMENTS_NO_REIMBURSEMENT_PROOF')
        self.assertEqual(D(j['reimbursement_failure_at_pilot_review']['net_cash']),68)
        self.assertFalse(j['reimbursement_failure_at_pilot_review']['scale_authorized'])

    def test_joint_cutoff_and_gross_commitment_include_vendor_principal(self):
        for gg,pp,reason in (
            (g(preproof_cap='112.49'),p(),'ALL_CONVERSION_COMMITMENT_CAP'),
            (g(starting_cash='112.49'),p(),'ALL_CONVERSION_CASH_BACKING_WITHOUT_RECEIPTS'),
            (g(),p(lag=8),'CUTOFF_CENSORS_ADVERSE_CLEARANCE'),
            (g(),p(pilot_design_contract=design(max_committed_expense='112.49')),'ALL_CONVERSION_COMMITMENT_CAP'),
        ):
            with self.subTest(reason=reason):
                v=fixed(pp,gg);self.assertFalse(v['fits']);self.assertIn(reason,v['failures']);self.assertIsNone(v['joined_threshold_path'])

    def test_principal_does_not_count_for_collected_target(self):
        v=fixed(p(),g(target=165,target_kind='collected_cash'))
        j=v['joined_threshold_path']
        self.assertIsNotNone(j)
        self.assertEqual(D(j['target_metric']),D(j['cleared_receipts']))
        self.assertGreater(D(j['cleared_vendor_principal']),0)
        self.assertGreater(j['scale_contacts'],0)

    def test_borne_and_direct_routes_have_different_costs_not_principal(self):
        direct=fixed(p(DIRECT));borne=fixed(p(BORNE))
        self.assertTrue(direct['fits']);self.assertFalse(borne['fits'])
        self.assertIn('TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY',borne['failures'])
        self.assertEqual(D(direct['maximum_all_outcome_commitment']),30)
        self.assertEqual(D(borne['maximum_all_outcome_commitment']),D('112.50'))
        self.assertEqual(D(direct['joined_threshold_path']['pilot']['cleared_vendor_principal']),0)
        self.assertEqual(D(borne['joined_threshold_path']['pilot']['cleared_vendor_principal']),0)
        self.assertEqual(D(direct['joined_threshold_path']['pilot']['net_cash']),134)
        self.assertEqual(D(borne['joined_threshold_path']['pilot']['net_cash']),68)

    def test_missed_reimbursement_stops_new_commitments_not_prior_accepted_fee(self):
        q=p(pilot=False,lag=1,contacts_per_day=1,capacity_per_day=1,reply_rate=1,close_rate=1)
        r=get(q,g(target=100))['reimbursement_failure_no_proof_release']
        self.assertEqual(r['booked_sales'],1);self.assertEqual(r['accepted_service_units'],1)
        self.assertEqual(D(r['collected_cash']),20)
        self.assertEqual(D(r['principal_outstanding']),D('8.25'))
        self.assertTrue(r['reimbursement_missed_and_new_commitments_stopped'])
        events=r['cash_events'];self.assertEqual([e['day'] for e in events if e['action']=='BOOK'],[0])
        self.assertEqual([e['day'] for e in events if e['action']=='MISSED_VENDOR_REIMBURSEMENT'],[1])

    def test_incomplete_contract_or_scope_still_refuses_no_fit_dispatch(self):
        for raw in (p(delivery_contract={}),p(pilot_design_contract={}),p(customer_prepay=True),
                    p(acquisition_cost_per_contact=None),p(owner_labor_contract={})):
            self.assertEqual(audit(raw)['verdict'],'INVALID')
        state,packet,q=fixture()
        controlled=p();qq=dict(q,payer_route_contract=controlled['payer_route_contract'],
                     delivery_contract=controlled['delivery_contract'],collection_days=2,
                     acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=1,
                     pilot_design_contract=controlled['pilot_design_contract'])
        r=invoke(state,[qq],g())
        b=r['proposals'][0]['gb2_binding']
        self.assertFalse(b['execution_authorized']);self.assertNotIn('protected_plan_review_request',b)
        self.assertIsNone(r['gb2_integration']['selected_plan'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unqualified_ledger_cannot_select_joint_diagnostic(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p()],g())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan']);self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
