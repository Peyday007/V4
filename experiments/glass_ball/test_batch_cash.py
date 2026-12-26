"""One-batch escrow/commitment controls. No actual market conversion is assumed."""
from decimal import Decimal as D
import os
from pathlib import Path
import json
import unittest

from test_plan_integration import fixture, invoke
from test_structural import GOAL
from planning import candidate, contract, read
from test_planning import A


class BatchCashTest(unittest.TestCase):
    def terms(self, **overrides):
        # Controlled fixture, intentionally NOT the actual source prices or paid demand.
        p=dict(A, mechanism='shared advertising coordination', buyer='local advertisers',
               offer='one paid ad slot', fulfillment='one shared print run', acquisition='direct outreach',
               price=100, cost_per_sale=5, fee_rate=.05, setup_cost=10,
               reply_rate=.2, close_rate=.5, contacts_per_day=20,
               setup_days=0, sales_days=0, collection_days=1, capacity_per_day=2,
               market_sales=10, evidence_ids=[], customer_prepay=True, inventory_required=False)
        p['batch_contract']={'minimum_paid_units':4,'maximum_paid_units':6,
            'booking_cutoff_day':3,'fulfillment_days':2,'refund_days':1,
            'shared_fulfillment_cost':200,'delivery_capacity_units':6}
        p['batch_contract'].update(overrides)
        return p

    def audit(self,p=None,g=None):
        state,_,_=fixture()
        g=g or dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6)
        return invoke(state,[p or self.terms()],g)['proposals'][0]

    def test_batch_shared_cost_once_and_deposits_restricted_until_completion(self):
        a=self.audit()
        b=a['conditional_batch_audit']
        strict=b['no_proof_release']
        self.assertEqual(strict['terminal_status'],'CANCELLED_PREPROOF_COMMITMENT')
        self.assertEqual(D(strict['net_cash']),-40)
        self.assertEqual(strict['fulfilled_units'],0)
        self.assertEqual(D(strict['refunds_paid']),600)
        funded=b['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(funded['terminal_status'],'COMPLETED')
        self.assertEqual(funded['fulfilled_units'],6)
        self.assertEqual(D(funded['total_spend']),270)
        self.assertEqual(D(funded['net_cash']),330)
        self.assertEqual(funded['first_target_day'],5)
        self.assertEqual(sum(e['action']=='COMMIT_BATCH' for e in funded['events']),1)
        self.assertTrue(all(D(e['earned_cash'])==0 for e in funded['events'] if e['day']<5))
        self.assertTrue(all(D(e['available_unrestricted_cash'])>=0 for e in funded['events']))
        self.assertFalse(a['execution_authorized'])
        self.assertFalse(a['commercially_supported'])

    def test_failed_threshold_and_unpaid_refund_do_not_count_as_cash(self):
        p=self.terms(minimum_paid_units=6,refund_days=5)
        p['market_sales']=4
        b=self.audit(p)['conditional_batch_audit']['no_proof_release']
        self.assertEqual(b['terminal_status'],'CANCELLED_MINIMUM_PAID_UNITS')
        self.assertEqual(b['fulfilled_units'],0)
        self.assertEqual(D(b['raw_cleared_deposits']),400)
        self.assertEqual(D(b['outstanding_refundable_cash']),400)
        self.assertEqual(D(b['collected_cash']),0)
        self.assertEqual(D(b['net_cash']),-30)
        self.assertFalse(b['meets_target'])

    def test_deposits_do_not_fund_guaranteed_refunds_or_late_delivery(self):
        p=self.terms()
        g=dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=40,deadline_days=6)
        b=self.audit(p,g)['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(b['terminal_status'],'CANCELLED_UNRESTRICTED_CASH')
        self.assertEqual(D(b['refunds_paid']),600)
        p=self.terms(fulfillment_days=4)
        b=self.audit(p)['conditional_batch_audit']['if_independent_proof_and_authorization_at_cutoff']
        self.assertEqual(b['terminal_status'],'CANCELLED_DELIVERY_AFTER_DEADLINE')
        self.assertEqual(D(b['collected_cash']),0)

    def test_invalid_batch_scope_and_unmodeled_refund_terms_fail_closed(self):
        for p in [self.terms(delivery_capacity_units=5),self.terms(minimum_paid_units=0),
                  self.terms(refund_days=None),self.terms(unknown_extra_cost=20),
                  dict(self.terms(),customer_prepay=False)]:
            with self.subTest(p=p):
                a=self.audit(p)
                self.assertIn(a['verdict'],('INVALID','MISSING_INPUTS','UNMODELED_TERMS'))
                self.assertNotIn('conditional_batch_audit',a)
                self.assertFalse(a['execution_authorized'])
        # No fallback to the existing scalar model from the legacy path.
        with self.assertRaises(ValueError):
            candidate(self.terms(),{},lambda *_:False)

    def test_cash_reconciliation_across_failure_success_and_zero_fee(self):
        for fee,threshold,day,cap in [(0,4,1,40),(.05,4,1,40),(.05,6,5,40),(.05,4,1,270)]:
            with self.subTest(fee=fee,threshold=threshold,day=day,cap=cap):
                p=self.terms(minimum_paid_units=threshold,refund_days=day)
                p['fee_rate']=fee
                if threshold==6:p['market_sales']=4
                g=dict(GOAL,target=300,cap=300,preproof_cap=cap,starting_cash=300,deadline_days=6)
                b=self.audit(p,g)['conditional_batch_audit']
                for key in ('no_proof_release','if_independent_proof_and_authorization_at_cutoff'):
                    r=b[key]; previous_day=-1
                    for e in r['events']:
                        self.assertGreaterEqual(e['day'],previous_day); previous_day=e['day']
                        earned,deposit,refunded,restricted=(D(e[k]) for k in ('earned_cash','raw_cleared_deposits','refunds_paid','outstanding_refundable_cash'))
                        self.assertEqual(deposit,earned+refunded+restricted)
                        self.assertEqual(D(e['available_unrestricted_cash']),D(g['starting_cash'])+earned-D(e['spent']))
                        self.assertEqual(D(e['cash_including_restricted_deposits']),D(e['available_unrestricted_cash'])+restricted)
                        self.assertLessEqual(D(e['committed_spend']),g['preproof_cap'] if key=='no_proof_release' or e['day']<p['batch_contract']['booking_cutoff_day'] else g['cap'])
                        self.assertGreaterEqual(D(e['unpaid_committed_expense']),0)
                        self.assertGreaterEqual(D(e['available_unrestricted_cash']),0)
                    self.assertEqual(D(r['collected_cash'])-D(r['total_spend']),D(r['net_cash']))
                    self.assertEqual(D(r['raw_cleared_deposits']),D(r['collected_cash'])+D(r['refunds_paid'])+D(r['outstanding_refundable_cash']))

    def test_single_unit_packet_cannot_certify_collective_batch(self):
        state,_,p=fixture()
        p.update(batch_contract=self.terms()['batch_contract'],customer_prepay=True)
        r=invoke(state,[p],dict(GOAL,cap=3000,starting_cash=3000,preproof_cap=1000,deadline_days=60))
        a=r['proposals'][0]
        self.assertIn('conditional_batch_audit',a)
        self.assertEqual(a['gb2_binding']['status'],'BATCH_TRANSLATION_REQUIRED')
        self.assertNotIn('objective_fit_review_request',a['gb2_binding'])
        self.assertFalse(a['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Actual immutable ledger required')
    def test_real_postcard_dossier_cannot_invent_slot_price_or_batch_commitment(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(path.read_text())['investigations']['dossiers']['pooled_local_advertising'][0]
        # Pin the original recorded failure; later dossiers append new evidence.
        self.assertEqual(d['verdict'],'OPEN')
        inputs={i['name']:i for i in d['model']['inputs']}
        self.assertIsNone(inputs['ad_slot_price']['low'])
        self.assertIsNone(inputs['printing_per_home']['low'])
        # Actual model multiplies postage/printing by an entire mailing, but
        # its unit is an ad slot; do not divide by guessed slots or treat
        # advertising/transport quotes as paid demand.
        self.assertIn('homes_in_mailing',d['model']['direct_costs'])
        p=self.terms(shared_fulfillment_cost=None)
        p.update(price=inputs['ad_slot_price']['low'])
        out=invoke(path,[p],dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6))
        a=out['proposals'][0]
        self.assertEqual(a['verdict'],'MISSING_INPUTS')
        self.assertNotIn('conditional_batch_audit',a)
        self.assertEqual(out['gb2_integration']['construction_worksheets'],[])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])

    def test_legacy_conditional_assumed_release_never_reserves_above_cap_before_first_clearance(self):
        p=candidate(dict(A,price=100,cost_per_sale=20,setup_cost=0,fee_rate=.05,
              setup_days=0,sales_days=0,collection_days=3,contacts_per_day=30,
              capacity_per_day=3,evidence_ids=[],customer_prepay=True),{},lambda *_:False)
        L=contract(dict(GOAL,cap=300,preproof_cap=25,starting_cash=100,deadline_days=8))
        r=read(p,L,trace=True)
        before=[]
        for e in r['cash_events']:
            if e['action']=='CLEAR':break
            before.append(e)
        self.assertTrue(any(e['action']=='BOOK' for e in before))
        self.assertTrue(all(D(e['committed_spend'])<=L['preproof'] for e in before))
