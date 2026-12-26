"""Scalar service delivery/clearance separation. No actual transactions."""
import copy
from decimal import Decimal as D
import json
import os
from pathlib import Path
import unittest
from goal2_captured_dossiers import historical_dossier
from test_acquisition_cash import terms
from test_plan_integration import fixture, invoke
from test_structural import GOAL, OLD
import test_structural

SCOPE="CASH_BACKED_SUPPLIER_COMMITMENT_THEN_ACCEPTED_SERVICE_THEN_CLEARANCE_NO_PREPAY_OR_POST_DELIVERY_CLAIMS_IN_SCENARIO"
def proposal(**changes):
    p=terms(0, setup_cost=0,setup_days=0,sales_days=0,collection_days=4,contacts_per_day=1,
            market_sales=1,capacity_per_day=1,reply_rate=1,close_rate=1,fee_rate=.05)
    p['delivery_contract']={'scope':SCOPE,'acceptance_lag_days':2,'post_acceptance_clearance_days':2,'late_clearance_sensitivity_days':3}
    p.update(changes);return p
def goal(**changes):
    return dict(GOAL,target=75,cap=100,starting_cash=100,preproof_cap=25,deadline_days=4)|changes
def audit(p=None,g=None):
    return invoke(fixture()[0],[proposal() if p is None else p],goal() if g is None else g)['proposals'][0]

class ScalarDelivery(unittest.TestCase):
    def test_exact_commit_accept_clear_order_and_adverse_late_receipt(self):
        a=audit();r=a['conditional_cash'];seq=a['conditional_execution_sequence']
        self.assertEqual(r['accepted_service_units'],1)
        self.assertEqual(r['settled_sales'],1)
        self.assertEqual(D(r['net_cash_after_pending_expense']),75)
        self.assertTrue(r['meets_target'])
        self.assertEqual([(e['day'],e['action']) for e in seq['cash_events'] if e['action'] in ('BOOK','ACCEPT_SERVICE','CLEAR')],[(0,'BOOK'),(2,'ACCEPT_SERVICE'),(4,'CLEAR')])
        late=a['late_clearance_sensitivity']['cash']
        self.assertEqual(late['accepted_service_units'],1)
        self.assertEqual(late['settled_sales'],0)
        self.assertEqual(D(late['earned_but_unpaid_cash']),100)
        self.assertEqual(D(late['unpaid_committed_expense']),5)
        self.assertEqual(D(late['net_cash_after_pending_expense']),-25)
        self.assertFalse(late['meets_target'])
        self.assertEqual(sum(D(e['spend_delta']) for e in late['cash_events']),20)
        self.assertEqual(sum(D(e['commitment_delta']) for e in late['cash_events']),25)
        self.assertEqual(sum(D(e['receipt_delta']) for e in late['cash_events']),0)
        self.assertFalse(a['execution_authorized'])
    def test_delivery_deadline_and_preproof_cap_are_binding(self):
        p=proposal(collection_days=7)
        p['delivery_contract']['acceptance_lag_days']=5
        a=audit(p)
        self.assertEqual(a['conditional_cash']['booked_sales'],0)
        self.assertFalse(a['conditional_cash']['meets_target'])
        a=audit(g=goal(preproof_cap=24))
        self.assertEqual(a['conditional_cash']['booked_sales'],0)
        self.assertFalse(a['conditional_cash']['meets_target'])
    def test_invalid_payment_order_extra_obligations_and_lag_mismatch_refused(self):
        bad=[proposal(customer_prepay=True),proposal(collection_days=2)]
        p=proposal();p['delivery_contract']['refund_rate']=.1;bad.append(p)
        p=proposal();p['delivery_contract']['scope']='UNVERIFIED_PREPAY';bad.append(p)
        p=proposal();p['batch_contract']={};bad.append(p)
        p=proposal();p['recurring_contract']={};bad.append(p)
        for q in bad:
            a=audit(q);self.assertEqual(a['verdict'],'INVALID');self.assertNotIn('conditional_cash',a)
    def test_legacy_actual_failed_plan_still_negative_without_fabricated_acceptance(self):
        a=test_structural.StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        self.assertEqual(a['conditional_cash']['settled_sales'],0)
        self.assertIsNone(a['conditional_cash']['accepted_service_units'])
        self.assertIsNone(a['conditional_cash']['earned_but_unpaid_cash'])
        self.assertFalse(a['execution_authorized'])
    def test_operating_plan_and_review_bind_dated_acceptance_not_actual_proof(self):
        s,_,p=fixture();r=proposal()
        p.update({k:v for k,v in r.items() if k not in ('mechanism','buyer','offer','acquisition','fulfillment','price','cost_per_sale','fee_rate')})
        p['collection_days']=4
        p.update(reply_rate=.5,close_rate=.5,contacts_per_day=4)
        g=goal(target=200,cap=2000,starting_cash=2000,preproof_cap=2000)
        a=invoke(s,[p],g)['proposals'][0]
        plan=a['conditional_operating_plan']
        fulfillment=next(x for x in plan['stages'] if x['id']=='fulfillment')
        self.assertEqual(fulfillment['modelled_acceptance_window_days'],[2,2])
        self.assertIsNone(fulfillment['actual_delivery_deadline'])
        self.assertFalse(fulfillment['established'])
        self.assertIn('fulfillment',next(x for x in plan['stages'] if x['id']=='clearance')['depends_on'])
        req=a['gb2_binding']['objective_fit_review_request']
        self.assertEqual(req['supplied_terms']['delivery_contract'],r['delivery_contract'])
        self.assertFalse(req['execution_authorized'])
    def test_zero_lag_payment_follows_acceptance_even_on_same_day(self):
        p=proposal(collection_days=0,market_sales=2,contacts_per_day=1)
        d=p['delivery_contract'];d.update(acceptance_lag_days=0,post_acceptance_clearance_days=0)
        a=audit(p,goal(target=150,preproof_cap=50,deadline_days=2))
        events=a['conditional_execution_sequence']['cash_events']
        self.assertEqual([(e['day'],e['action']) for e in events if e['action'] in ('BOOK','ACCEPT_SERVICE','CLEAR')],
                         [(0,'BOOK'),(0,'ACCEPT_SERVICE'),(0,'CLEAR'),(1,'BOOK'),(1,'ACCEPT_SERVICE'),(1,'CLEAR')])
        self.assertEqual(a['conditional_cash']['accepted_service_units'],2)
        self.assertEqual(D(a['conditional_cash']['net_cash_after_pending_expense']),150)
        self.assertTrue(all(D(e['earned_but_unpaid_cash'])>=0 for e in events))
        late=a['late_clearance_sensitivity']['cash']
        self.assertEqual(late['accepted_service_units'],2)
        self.assertEqual(late['settled_sales'],0)
        self.assertEqual(D(late['earned_but_unpaid_cash']),200)
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_real_service_dossier_no_payment_or_delivery_proof(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=historical_dossier(json.loads(path.read_text())['investigations']['dossiers'],'emergency_generator_monthly_test')
        self.assertFalse(d['model']['support']['cash_timing']['established'])
        self.assertIsNone(d['result'])
        a=invoke(path,[proposal()],goal())
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertFalse(a['execution_authorized'])
