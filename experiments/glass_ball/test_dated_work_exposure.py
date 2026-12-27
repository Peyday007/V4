"""Controlled timelines from historical cost assumptions, not actual outcomes."""
import copy
import unittest
from test_preproof_work_exposure import audit, GOAL, HISTORICAL

SCOPE='ORDERED_INTAKE_WORK_ACCEPTANCE_CAPTURE_CLEARANCE_FULL_REFUND_AND_CLOSURE'
TERMS=dict(HISTORICAL,maximum_attempted_intakes=2,revision_scope='BOUNDED',revision_round_limit=2)
G=dict(GOAL,starting_cash=300)

def ordered(rows):
    return [dict(day=day,sequence=i+1,owner_minutes=0,**row) for i,(day,row) in enumerate(rows)]

def action(kind,**kw):return dict(kind=kind,**kw)

def intake(order,payer,**kw):
    return action('INTAKE',order_id=order,payer_id=payer,price=1250,work_ceiling=110,
                  revision_round_limit=2,revision_cost_ceiling=3,fee_ceiling=5,
                  close_not_before_day=37,**kw)

def model(events,terms=TERMS,goal=G,*,local_scope=None,**kw):
    extra={'dated_work_contract':dict(dict(scope=SCOPE,events=events,minimum_paid_amount_per_order=1250,capture_proof_deadline_day=14),**kw)}
    if local_scope is not None:extra['local_scope']=local_scope
    return audit(terms,goal,extra)[1]

def timeline(p):return p['conditional_dated_work_audit']

def two_orders():
    return ordered([(0,action('FIXED_SPEND',amount=57)),
        (1,intake('a','buyer-a')),(1,action('WORK_SPEND',order_id='a',amount=110)),
        (1,intake('b','buyer-b')),(1,action('WORK_SPEND',order_id='b',amount=110)),
        (10,action('ACCEPT',order_id='a')),(10,action('CAPTURE',order_id='a',amount=1250,fee=5)),
        (12,action('ACCEPT',order_id='b')),(12,action('CAPTURE',order_id='b',amount=1250,fee=5)),
        (24,action('PAYOUT',order_id='a',amount=1245)),(24,action('PAYOUT',order_id='b',amount=1245)),
        (37,action('CLOSE',order_id='a')),(37,action('CLOSE',order_id='b'))])

class DatedWork(unittest.TestCase):
    def test_capture_not_clearance_and_obligations_at_deadline(self):
        p=model(two_orders());a=timeline(p)
        self.assertEqual(a['first_capture_threshold']['day'],12)
        self.assertEqual(a['first_cleared_threshold']['day'],24)
        d=a['at_objective_deadline']
        self.assertEqual(d['bank_cash_delta'],'2213')
        self.assertEqual(d['cumulative_expense'],'287')
        self.assertEqual(d['retained_expense_commitments'],'12')
        self.assertEqual(d['retained_refund_cash_reserve'],'2500')
        self.assertEqual(d['committed_expense'],'299')
        self.assertEqual(a['peak_required_opening_cash'],'299')
        self.assertEqual(a['final']['retained_expense_commitments'],'0')
        self.assertEqual(a['final']['retained_refund_cash_reserve'],'0')
        self.assertEqual(a['at_objective_deadline']['open_intakes'],['a','b'])
        self.assertFalse(p['execution_authorized'])
        self.assertNotIn('conditional_cash',p)
    def test_unpaid_attempt_counts_and_cannot_credit_receipts(self):
        rows=ordered([(0,action('FIXED_SPEND',amount=57)),(1,intake('a','buyer-a')),
                      (2,action('WORK_SPEND',order_id='a',amount=110)),(37,action('CLOSE',order_id='a'))])
        a=timeline(model(rows))
        self.assertIsNone(a['first_capture_threshold'])
        self.assertEqual(a['at_objective_deadline']['bank_cash_delta'],'-167')
        self.assertEqual(a['at_objective_deadline']['retained_expense_commitments'],'11')
        self.assertEqual(a['peak_required_opening_cash'],'178')
        self.assertEqual(a['final']['cumulative_expense'],'167')
    def test_refund_before_vs_after_payout_no_double_fee(self):
        base=[(0,action('FIXED_SPEND',amount=57)),(1,intake('a','buyer-a')),
              (2,action('WORK_SPEND',order_id='a',amount=110)),(3,action('ACCEPT',order_id='a')),
              (3,action('CAPTURE',order_id='a',amount=1250,fee=5))]
        for middle in ([],[(4,action('PAYOUT',order_id='a',amount=1245))]):
            a=timeline(model(ordered(base+middle+[(5,action('REFUND',order_id='a',amount=1250)),
                                                   (37,action('CLOSE',order_id='a'))])))
            self.assertEqual(a['final']['bank_cash_delta'],'-172')
            self.assertEqual(a['final']['cumulative_expense'],'172')
            self.assertEqual(a['final']['net_captured_after_refunds'],'0')
            self.assertEqual(a['final']['gross_cleared_net_refunds'],'0')
    def test_same_payer_does_not_release_and_refund_revokes_threshold(self):
        rows=two_orders();rows[3]['payer_id']='buyer-a'
        self.assertIsNone(timeline(model(rows))['first_cleared_threshold'])
        rows=two_orders()[:-2]
        rows.append(dict(day=25,sequence=12,owner_minutes=0,kind='REFUND',order_id='b',amount=1250))
        a=timeline(model(rows))
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],1)
        self.assertEqual(a['proof_reversal_events'],[{'day':25,'sequence':12}])
    def test_incomplete_or_ambiguous_events_fail_closed(self):
        rows=two_orders()
        controls=[rows[1:],rows[0:1]+rows[2:],rows[:5]+rows[6:]]
        # missing setup is a retained unpaid reserve, not illegal by itself;
        # missing intake/acceptance are structurally invalid.
        for bad in controls[1:]:
            with self.subTest(bad=bad):
                self.assertEqual(model(bad)['verdict'],'INVALID')
        bad=copy.deepcopy(rows);bad[1]['sequence']=bad[0]['sequence']
        self.assertEqual(model(bad)['verdict'],'INVALID')
        bad=copy.deepcopy(rows);bad[-1]['day']=24
        self.assertEqual(model(bad)['verdict'],'INVALID')
        bad=copy.deepcopy(rows);bad[10]['amount']=1250
        self.assertEqual(model(bad)['verdict'],'INVALID')
        bad=copy.deepcopy(rows);bad[1]['day']=None
        self.assertEqual(model(bad)['verdict'],'INVALID')
        a=timeline(model(rows[:5],terms=HISTORICAL))
        self.assertEqual(a['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_TIMELINE_BASIS')
    def test_early_expansion_and_existing_cash_cap(self):
        rows=two_orders();rows.insert(9,dict(day=13,sequence=10,owner_minutes=0,kind='OTHER_SPEND',amount=200))
        for i,r in enumerate(rows):r['sequence']=i+1
        a=timeline(model(rows))
        self.assertFalse(a['before_cleared_threshold_cap_fits'])
        self.assertFalse(a['no_proof_release_cap_fits'])
        self.assertFalse(a['cash_backing_fits'])
        self.assertEqual(a['peak_required_opening_cash'],'499')
    def test_revision_reserve_spend_and_late_owner_capacity(self):
        rows=two_orders()[:-2]
        rows.extend(ordered([(31,action('REVISION_SPEND',order_id='a',amount=3)),
                             (31,action('REVISION_SPEND',order_id='a',amount=3)),
                             (37,action('CLOSE',order_id='a')),(37,action('CLOSE',order_id='b'))]))
        for i,r in enumerate(rows):r['sequence']=i+1
        rows[-4]['owner_minutes']=2
        a=timeline(model(rows))
        self.assertEqual(a['at_objective_deadline']['retained_expense_commitments'],'12')
        self.assertEqual(a['final']['cumulative_expense'],'293')
        self.assertEqual(a['postdeadline_owner_minutes'],2)
        rows.insert(-2,dict(day=32,sequence=99,owner_minutes=0,kind='REVISION_SPEND',order_id='a',amount=0))
        for i,r in enumerate(rows):r['sequence']=i+1
        self.assertEqual(model(rows)['verdict'],'INVALID')

    def test_late_acceptance_and_payment_never_retroactively_count(self):
        rows=ordered([(0,action('FIXED_SPEND',amount=57)),(1,intake('a','buyer-a')),
                      (31,action('WORK_SPEND',order_id='a',amount=110)),
                      (31,action('ACCEPT',order_id='a')),(31,action('CAPTURE',order_id='a',amount=1250,fee=5)),
                      (35,action('PAYOUT',order_id='a',amount=1245)),(37,action('CLOSE',order_id='a'))])
        a=timeline(model(rows))
        self.assertEqual(a['at_objective_deadline']['gross_cleared_net_refunds'],'0')
        self.assertEqual(a['at_objective_deadline']['retained_expense_commitments'],'121')
        self.assertEqual(a['final']['gross_cleared_net_refunds'],'1250')
        self.assertEqual(a['final']['bank_cash_delta'],'1078')

    def test_case_variant_duplicate_identity_and_cap_envelope(self):
        rows=two_orders();rows[3]['payer_id']='BUYER-A'
        self.assertIsNone(timeline(model(rows))['first_cleared_threshold'])
        rows=two_orders();rows[3]['order_id']='A'
        self.assertEqual(model(rows)['verdict'],'INVALID')
        # Even a low-volume outcome cannot green an oversized declared risk envelope.
        p=model(two_orders(),terms=dict(TERMS,maximum_attempted_intakes=3))
        a=timeline(p);self.assertTrue(a['cash_backing_fits'])
        self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')

    def test_daily_total_owner_and_peak_cash_limits_reused(self):
        from planning import OWNER_TIME_SCOPE
        from test_objective_funding import funded, MARKET
        from test_peak_funding_windows import windowed
        rows=two_orders()
        rows[1]['owner_minutes']=5;rows[2]['owner_minutes']=6
        g=dict(G,owner_time_budget={'scope':OWNER_TIME_SCOPE,'total_remaining_minutes':11,
                                    'available_minutes_by_day':[11]*31})
        a=timeline(model(rows,goal=g));self.assertTrue(a['owner_time_fits'])
        g['owner_time_budget']['available_minutes_by_day'][1]=10
        self.assertFalse(timeline(model(rows,goal=g))['owner_time_fits'])
        base=funded(dict(G,starting_cash=500),prior_goal_spent=0,prior_goal_held_unpaid=0,
                    other_unavailable_cash_excluding_goal_held_unpaid=0)
        for total,expected in [(309,True),(308,False)]:
            gg=windowed(base,total=total,before=309,weekly=305)
            a=timeline(model(rows,goal=gg,local_scope=MARKET));self.assertEqual(a['peak_funding_check']['fits'],expected)


    def test_proof_payment_floor_and_capture_deadline_are_not_guessed(self):
        rows=two_orders()
        for floor,cutoff in [(1251,14),(1250,11)]:
            a=timeline(model(rows,minimum_paid_amount_per_order=floor,capture_proof_deadline_day=cutoff))
            self.assertIsNone(a['first_capture_threshold'])
            self.assertIsNone(a['first_cleared_threshold'])
        self.assertEqual(model(rows,minimum_paid_amount_per_order=0)['verdict'],'INVALID')
        self.assertEqual(model(rows,capture_proof_deadline_day=31)['verdict'],'INVALID')

    def test_collected_vs_conservative_net_objective_and_deadline(self):
        rows=two_orders()
        gross=timeline(model(rows,goal=dict(G,target=2500)))['conditional_objective_check']
        self.assertEqual(gross['amount'],'2500')
        self.assertTrue(gross['target_met_on_declared_path'])
        net=timeline(model(rows,goal=dict(G,target=1,target_kind='net_cash')))['conditional_objective_check']
        self.assertEqual(net['amount'],'-299')
        self.assertFalse(net['target_met_on_declared_path'])
