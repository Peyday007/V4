"""Controlled payer-route tests; no local buyer, supplier or fee established."""
import copy
import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch
import qualification
from plan_integration import fingerprint
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import prepare, invoke as protected_invoke, read as review_records
from decimal import Decimal as D
from planning import structural_guidance, candidate, contract, read, map_mechanisms
from test_plan_integration import fixture, invoke

SCOPE='OWN_EARNED_FEE_ONLY_VENDOR_PAYMENT_EXCLUDED_FROM_OTHER_COSTS'
DIRECT='BUYER_PAYS_VENDOR_DIRECT'
BORNE='COORDINATOR_BEAR_UNREIMBURSED'
ADVANCE='COORDINATOR_ADVANCES_REIMBURSED'
def goal(**kw):
    return dict(dict(objective='Hypothetical earned net cash',target=20,target_kind='net_cash',
                cap=100,preproof_cap=100,starting_cash=100,deadline_days=3),**kw)
def proposal(route=DIRECT,**kw):
    q=dict(mechanism='Separate coordination service',buyer='specific buyer',offer='one coordination engagement',
        acquisition='eligible channel',fulfillment='matched vendor',price=20,cost_per_sale=0,setup_cost=0,
        fee_rate=0,reply_rate=1,close_rate=1,setup_days=0,sales_days=0,collection_days=1,contacts_per_day=1,
        market_sales=1,capacity_per_day=1,customer_prepay=False,inventory_required=False,evidence_ids=[])
    q.update(payer_route_contract=dict(scope=SCOPE,route=route,vendor_amount_per_sale='8.25',
        reimbursement_lag_days=2 if route==ADVANCE else None))
    return dict(q,**kw)
def audit(route=DIRECT,g=None,**kw):
    return structural_guidance(g or goal(),[proposal(route,**kw)],{},lambda *a:False)['proposals'][0]

class PayerRouteTests(unittest.TestCase):
    def test_three_same_amounts_different_cash_routes(self):
        cases={}
        for route in (DIRECT,BORNE,ADVANCE):
            a=audit(route)
            self.assertEqual(a['verdict'],'PAYER_ROUTE_CONDITIONAL_AUDIT_NOT_FIT_VERIFIED')
            self.assertFalse(a['execution_authorized'])
            cases[route]=a['conditional_payer_route_audit']['no_proof_release']
        for route,r in cases.items():
            self.assertEqual(D(r['collected_cash']),20)
            self.assertEqual(D(r['booked_revenue']),20)
            self.assertEqual(D(r['net_cash']),D(20) if route!=BORNE else D('11.75'))
            self.assertEqual(D(r['peak_working_cash']),D(0) if route==DIRECT else D('8.25'))
            self.assertEqual(D(r['committed_spend']),D(0) if route==DIRECT else D('8.25'))
        a=cases[ADVANCE]
        self.assertEqual(D(a['vendor_advance_disbursed']),D('8.25'))
        self.assertEqual(D(a['principal_reimbursed']),D('8.25'))
        self.assertEqual(D(a['principal_outstanding']),0)
        self.assertEqual(a['first_target_day'],2)
        self.assertEqual(cases[DIRECT]['first_target_day'],1)
        self.assertFalse(cases[BORNE]['meets_target'])
        e=next(x for x in a['cash_events'] if x['action']=='CLEAR_VENDOR_REIMBURSEMENT')
        self.assertEqual(D(e['receipt_delta']),0)
        self.assertEqual(D(e['principal_reimbursement_delta']),D('8.25'))
    def test_never_count_principal_as_earned_collection_or_retrofinance(self):
        a=audit(ADVANCE,g=goal(target=25,target_kind='collected_cash'))['conditional_payer_route_audit']['no_proof_release']
        self.assertEqual(D(a['collected_cash']),20);self.assertFalse(a['meets_target'])
        for g in (goal(starting_cash=8),goal(preproof_cap=8),goal(cap=8,preproof_cap=8)):
            r=audit(ADVANCE,g=g)['conditional_payer_route_audit']['no_proof_release']
            self.assertEqual(r['booked_sales'],0)
            self.assertEqual(D(r['principal_reimbursed']),0)
        a=audit(ADVANCE,g=goal(deadline_days=1))['conditional_payer_route_audit']['no_proof_release']
        self.assertEqual(D(a['principal_outstanding']),D('8.25'))
        self.assertEqual(D(a['net_cash']),D('11.75'));self.assertFalse(a['meets_target'])
    def test_reimbursement_failure_counts_cash_loss_and_gross_cap(self):
        a=audit(ADVANCE,g=goal(target=40,cap=16,preproof_cap=16),market_sales=3)['conditional_payer_route_audit']
        r=a['no_proof_release'];self.assertEqual(r['booked_sales'],1)
        self.assertEqual(D(r['committed_spend']),D('8.25'))
        fail=a['reimbursement_failure_no_proof_release']
        self.assertEqual(D(fail['principal_reimbursed']),0)
        self.assertEqual(D(fail['net_cash']),D('11.75'))
        self.assertEqual(D(fail['principal_outstanding']),D('8.25'))
        self.assertFalse(fail['meets_target'])
    def test_failed_principal_cannot_erase_bookings_with_hindsight(self):
        terms=dict(proposal(ADVANCE)['payer_route_contract'],reimbursement_lag_days=1)
        r=audit(ADVANCE,g=goal(target=20),price=5,market_sales=100,
                payer_route_contract=terms)['conditional_payer_route_audit']['reimbursement_failure_no_proof_release']
        self.assertEqual(r['booked_sales'],1)
        self.assertEqual(D(r['net_cash']),D('-3.25'))
        self.assertTrue(r['reimbursement_missed_and_new_commitments_stopped'])
        self.assertEqual([e['day'] for e in r['cash_events'] if e['action']=='BOOK'],[0])
        self.assertEqual([e['day'] for e in r['cash_events'] if e['action']=='MISSED_VENDOR_REIMBURSEMENT'],[1])
        self.assertEqual(D(r['principal_outstanding']),D('8.25'))
    def test_direct_payment_amount_unknown_stays_unknown(self):
        terms=dict(proposal(DIRECT)['payer_route_contract'],vendor_amount_per_sale=None)
        a=audit(DIRECT,payer_route_contract=terms)['conditional_payer_route_audit']
        self.assertIsNone(a['no_proof_release']['vendor_amount_outside_operator_cash'])
        self.assertEqual(a['status'],'HOLD_JOINT_MODEL_AND_LOCAL_EVIDENCE')
        self.assertFalse(a['execution_authorized'])
    def test_unsupported_mixed_contracts_and_missing_fee_refuse(self):
        for kw in (dict(customer_prepay=True),dict(batch_contract={}),dict(recurring_contract={}),
                   dict(pilot_design_contract={}),dict(delivery_contract={}),dict(owner_labor_contract={}),
                   dict(payer_route_contract=dict(scope=SCOPE,route=ADVANCE,vendor_amount_per_sale='8.25',reimbursement_lag_days=None))):
            self.assertEqual(audit(ADVANCE,**kw)['verdict'],'INVALID')
        self.assertEqual(audit(DIRECT,price=None)['verdict'],'MISSING_INPUTS')
        with self.assertRaises(ValueError):candidate(proposal(),{},lambda *x:False)
    def test_mock_candidate_pass_cannot_dispatch_payer_route_fit(self):
        state,packet,p,g,refs,target,_=prepare()
        q=dict(p,payer_route_contract=proposal(ADVANCE)['payer_route_contract'])
        authority=SimpleNamespace()
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True) as gate, \
             patch.object(authority,'authenticated_response',side_effect=AssertionError('No fit lookup for payer diagnostic'),create=True) as getter, \
             patch.dict(sys.modules,review_authority=authority):
            r=protected_invoke(state,q,g,refs,[target['fingerprint']+':43'])
            gate.assert_called_once_with(packet,42,issue_number=2)
            getter.assert_not_called()
        b=r['proposals'][0]['gb2_binding']
        self.assertTrue(b['candidate_qualification_authenticated'])
        self.assertEqual(b['plan_review_resolution'],b['payer_route_hold'])
        self.assertEqual(b['payer_route_hold']['audit_sha256'],fingerprint(r['proposals'][0]['conditional_payer_route_audit']))
        for key in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'):
            self.assertNotIn(key,b)
        self.assertFalse(review_records(r)[0]['review_identity_authenticated'])
        self.assertFalse(b['execution_authorized'])
        self.assertIsNone(r['gb2_integration']['selected_plan'])
    def test_current_packet_diagnostic_hold_no_fit_request(self):
        state,packet,p=fixture()
        q=dict(p,payer_route_contract=proposal(ADVANCE)['payer_route_contract'])
        a=invoke(state,[q],goal(deadline_days=35))
        b=a['proposals'][0]['gb2_binding']
        self.assertEqual(b['status'],'LOCAL_PAYER_ROUTE_DIAGNOSTIC_ONLY')
        self.assertNotIn('objective_fit_review_request',b);self.assertNotIn('source_to_local_translation_request',b)
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertFalse(b['execution_authorized'])
