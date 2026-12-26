"""Controlled cash-target regressions and historical negative checks; no market claims."""
from decimal import Decimal as D
import os
from pathlib import Path
import unittest
from planning import candidate, contract, read
from test_acquisition_cash import terms
from test_plan_integration import fixture, invoke
from test_structural import GOAL, OLD
import test_structural


def controlled(prepay):
    # Two orders on days 0,1; clearance on days 2,3. At the first
    # clearance, the second order's expense is already committed.
    p=terms(0,price=100,cost_per_sale=50,fee_rate=.1,setup_cost=0,setup_days=0,
            sales_days=0,collection_days=2,contacts_per_day=1,reply_rate=1,close_rate=1,
            market_sales=2,capacity_per_day=1,customer_prepay=prepay)
    g=dict(GOAL,target=40 if prepay else 10,cap=120,preproof_cap=120,starting_cash=120,deadline_days=4)
    return p,g

class CommittedTarget(unittest.TestCase):
    def test_legacy_prepay_target_deducts_unpaid_supplier_and_fee(self):
        p,g=controlled(True)
        r=read(candidate(p,{},lambda *_:False),contract(g),trace=True)
        self.assertEqual(r['first_target_day'],3)
        self.assertEqual(D(r['net_cash_after_pending_expense']),80)
        clear=[e for e in r['cash_events'] if e['action']=='CLEAR']
        self.assertEqual(D(clear[0]['unpaid_committed_expense']),60)
        self.assertEqual(D(clear[0]['net_cash_after_pending_expense']),-20)
        self.assertEqual(D(clear[1]['net_cash_after_pending_expense']),80)
        self.assertTrue(r['meets_target'])

    def test_legacy_nonprepay_deducts_unpaid_fees_and_gross_is_separate(self):
        p,g=controlled(False)
        p.update(cost_per_sale=20,fee_rate=.5)
        g.update(cap=140,preproof_cap=140,starting_cash=140)
        r=read(candidate(p,{},lambda *_:False),contract(g),trace=True)
        self.assertEqual(r['first_target_day'],3)
        self.assertEqual(D(r['net_cash_after_pending_expense']),60)
        self.assertEqual(D(next(e for e in r['cash_events'] if e['action']=='CLEAR')['net_cash_after_pending_expense']),-40)
        gross=read(candidate(p,{},lambda *_:False),contract(dict(g,target_kind='collected_cash',target=100)))
        self.assertEqual(gross['first_target_day'],2)
        self.assertEqual(D(gross['collected_cash']),200)
        self.assertEqual(D(gross['net_cash_after_pending_expense']),60)

    def test_runtime_plan_and_review_audit_use_identical_conservative_metric(self):
        p,g=controlled(True)
        a=invoke(fixture()[0],[p],g)['proposals'][0]
        self.assertEqual(a['conditional_cash']['first_target_day'],3)
        self.assertEqual(a['conditional_execution_sequence']['no_proof_release']['cash']['first_target_day'],3)
        out=a['conditional_operating_plan']['modeled_outcome']
        self.assertEqual(D(out['net_cash_after_pending_expense']),80)
        self.assertEqual(out['first_target_day'],3)
        self.assertFalse(a['execution_authorized'])

    def test_actual_prior_bad_plan_still_zero_clearance_and_negative(self):
        a=test_structural.StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        r=a['conditional_cash']
        self.assertEqual(r['settled_sales'],0)
        self.assertEqual(D(r['net_cash_after_pending_expense']),-50)
        self.assertFalse(r['meets_target']);self.assertIsNone(r['first_target_day'])
        self.assertFalse(a['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_real_ledger_cannot_select_a_plan(self):
        p,g=controlled(True)
        a=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertFalse(a['execution_authorized'])
