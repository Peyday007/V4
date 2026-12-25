"""Controlled offline cash controls; no actual transactions or authorizations."""
from decimal import Decimal as D
import unittest

from planning import candidate, contract, read
from test_plan_integration import fixture, invoke
from test_structural import GOAL


class CashSequence(unittest.TestCase):
    def plan(self, prepay):
        _,_,proposal=fixture()
        proposal.update(price=100,cost_per_sale=20,fee_rate=.05,setup_cost=10,
                        setup_days=1,sales_days=2,collection_days=2,contacts_per_day=10,
                        reply_rate=.5,close_rate=.2,market_sales=10,capacity_per_day=2,
                        customer_prepay=prepay)
        goal=dict(GOAL,target=250,cap=300,preproof_cap=60,starting_cash=100,deadline_days=12)
        return proposal,goal

    def test_trace_reconciles_each_event_and_separates_clearance_from_booking(self):
        for prepay in (False,True):
            with self.subTest(prepay=prepay):
                raw,g=self.plan(prepay)
                p=candidate(raw,{},lambda *_:False)
                L=contract(g)
                expected=read(p,L)
                result=read(p,L,trace=True)
                events=result.pop('cash_events')
                self.assertEqual(result,expected)
                self.assertEqual(events[0]['action'],'SETUP_SPEND')
                order=next(e for e in events if e['action']=='BOOK')
                first=next(e for e in events if e['action']=='CLEAR')
                self.assertEqual(order['day'],3)
                self.assertEqual(first['day'],5)
                self.assertEqual(D(order['spend_delta']),D(0 if prepay else 20))
                self.assertEqual(D(first['receipt_delta']),D(100))
                self.assertEqual(D(first['spend_delta']),D(25 if prepay else 5))
                spent=received=committed=D(0)
                booked=cleared=0
                for e in events:
                    spent+=D(e['spend_delta']); received+=D(e['receipt_delta'])
                    committed+=D(e['commitment_delta'])
                    booked+=e['booked_delta']; cleared+=e['settled_delta']
                    self.assertEqual(D(e['available_cash']),L['cash']+received-spent)
                    self.assertEqual(D(e['unpaid_committed_expense']),committed-spent)
                    self.assertEqual(e['unsettled_sales'],booked-cleared)
                    self.assertGreaterEqual(D(e['available_cash']),0)
                    self.assertLessEqual(committed,L['cap'])
                self.assertEqual(str(received),expected['collected_cash'])
                self.assertEqual(spent,D(expected['total_spend']))
                self.assertEqual(committed,D(expected['committed_spend']))
                self.assertEqual(cleared,expected['settled_sales'])

    def test_without_independent_proof_cap_still_applies_after_first_clearance(self):
        for prepay in (False,True):
            with self.subTest(prepay=prepay):
                raw,g=self.plan(prepay)
                p=candidate(raw,{},lambda *_:False); L=contract(g)
                baseline=read(p,L)
                strict=read(p,L,trace=True,allow_assumed_proof_release=False)
                self.assertTrue(baseline['meets_target'])
                self.assertFalse(strict['meets_target'])
                self.assertEqual(strict['settled_sales'],2)
                self.assertEqual(D(strict['committed_spend']),D(60))
                self.assertTrue(any(e['action']=='CLEAR' for e in strict['cash_events']))
                self.assertTrue(all(D(e['committed_spend'])<=L['preproof'] for e in strict['cash_events']))

    def test_prepaid_sale_not_proof_or_authorization_in_actual_gb1(self):
        state,_,_=fixture()
        raw,g=self.plan(True)
        result=invoke(state,[raw],g)['proposals'][0]
        schedule=result['conditional_execution_sequence']
        self.assertTrue(result['conditional_cash']['meets_target'])
        self.assertFalse(schedule['no_proof_release']['cash']['meets_target'])
        self.assertEqual(schedule['status'],'CONDITIONAL_ONLY')
        self.assertFalse(schedule['proof_gate']['released'])
        self.assertFalse(schedule['execution_authorized'])
        self.assertFalse(result['execution_authorized'])
        self.assertTrue(schedule['cash_events'])
        self.assertEqual(schedule['proof_gate']['current_max_committed_expense'],'60')
        self.assertEqual(schedule['proof_gate']['max_incremental_commitment_over_setup'],'50')
        self.assertEqual(schedule['proof_gate']['first_clearance_is_proof'],False)
        self.assertTrue(schedule['requires_proof_release'])
        self.assertFalse(schedule['target_reachable_under_assumed_terms_without_release'])
        self.assertEqual(schedule['proof_gate']['thresholds_for_full_objective']['required_settled_sales'],4)
        self.assertEqual(schedule['proof_gate']['thresholds_for_full_objective']['latest_sale_booking_day'],10)

    def test_no_late_settlement_or_new_commitment_if_setup_unaffordable(self):
        state,_,_=fixture()
        raw,g=self.plan(False)
        for altered in [dict(raw,collection_days=20),dict(raw,setup_cost=61)]:
            r=invoke(state,[altered],g)['proposals'][0]
            s=r['conditional_execution_sequence']
            self.assertFalse(r['conditional_cash']['meets_target'])
            self.assertFalse(any(e['action']=='BOOK' for e in s['cash_events']))
            self.assertFalse(s['execution_authorized'])

    def test_same_day_events_and_zero_cost_preserve_order_and_cap(self):
        for prepay in (False,True):
            for cost in (0,20):
                with self.subTest(prepay=prepay,cost=cost):
                    raw,g=self.plan(prepay)
                    raw.update(collection_days=0,cost_per_sale=cost,fee_rate=0)
                    p=candidate(raw,{},lambda *_:False); L=contract(g)
                    r=read(p,L,trace=True,allow_assumed_proof_release=False)
                    events=r['cash_events'][1:]
                    self.assertTrue(events)
                    for book,clear in zip(events[::2],events[1::2]):
                        self.assertEqual((book['action'],clear['action']),('BOOK','CLEAR'))
                        self.assertEqual(book['day'],clear['day'])
                        self.assertEqual(book['booked_delta'],clear['settled_delta'])
                        self.assertEqual(clear['unsettled_sales'],0)
                        self.assertLessEqual(D(clear['committed_spend']),L['preproof'])
                        self.assertEqual(D(clear['unpaid_committed_expense']),0)
