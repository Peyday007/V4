"""Controlled deadline/late-clearance paths with historical E-2 amounts."""
import unittest
import test_dated_work_exposure as dated
import test_work_at_risk_fit_bridge as bridge
from planning import OWNER_TIME_SCOPE


def goal(target=2500,**kw):
    return dict(dict(dated.G,target=target,owner_time_budget={'scope':OWNER_TIME_SCOPE,
                'total_remaining_minutes':0,'available_minutes_by_day':[0]*31}),**kw)


def late_payouts(day=35):
    rows=dated.two_orders()
    for r in rows:
        if r['kind']=='PAYOUT':r['day']=day
    return rows


def ordered(rows):
    return [dict(r,sequence=i+1) for i,r in enumerate(sorted(rows,key=lambda r:r['day']))]


def zero_cost_receipt(order,price,payout_day,close_day,*,capture_day=2):
    intake=dict(dated.intake(order,'buyer-'+order),price=price,work_ceiling=0,
                revision_round_limit=0,revision_cost_ceiling=0,fee_ceiling=0,close_not_before_day=close_day)
    pairs=[(1,intake),(capture_day,dated.action('ACCEPT',order_id=order)),
           (capture_day,dated.action('CAPTURE',order_id=order,amount=price,fee=0)),
           (payout_day,dated.action('PAYOUT',order_id=order,amount=price)),
           (close_day,dated.action('CLOSE',order_id=order))]
    return dated.ordered(pairs)


def low_receipt_then_late_proof():
    return ordered(late_payouts()+zero_cost_receipt('c',100,2,2))


def replacement_after_deadline():
    return ordered(dated.two_orders()+zero_cost_receipt('c',1250,35,37)+
                   dated.ordered([(29,dated.action('REFUND',order_id='b',amount=1250))]))


class DeadlineProof(unittest.TestCase):
    def test_late_clearance_cannot_complete_diagnostic_at_deadline(self):
        a=dated.timeline(dated.model(late_payouts(),goal=goal()))
        self.assertEqual(a['first_cleared_threshold']['day'],35)
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],0)
        self.assertEqual(a['final']['cleared_distinct_unrefunded_payers'],2)
        self.assertEqual(a['at_objective_deadline']['gross_cleared_net_refunds'],'0')
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertFalse(a['execution_authorized'])

    def test_target_met_by_below_floor_payment_is_not_timely_proof(self):
        a=dated.timeline(dated.model(low_receipt_then_late_proof(),
                terms=dict(dated.TERMS,maximum_attempted_intakes=3),goal=goal(100,preproof_cap=500,starting_cash=500)))
        self.assertTrue(a['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(a['conditional_objective_check']['amount'],'100')
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],0)
        self.assertEqual(a['final']['cleared_distinct_unrefunded_payers'],2)
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')

    def test_refund_reversal_is_not_backfilled_by_late_replacement(self):
        a=dated.timeline(dated.model(replacement_after_deadline(),
                terms=dict(dated.TERMS,maximum_attempted_intakes=3),goal=goal(1000,preproof_cap=500,starting_cash=500)))
        self.assertEqual(a['first_cleared_threshold']['day'],24)
        self.assertEqual(a['proof_reversal_events'][0]['day'],29)
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],1)
        self.assertEqual(a['final']['cleared_distinct_unrefunded_payers'],2)
        self.assertTrue(a['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')

    def test_exact_deadline_is_inclusive_and_postdeadline_refund_still_revokes(self):
        a=dated.timeline(dated.model(late_payouts(30),goal=goal()))
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],2)
        self.assertEqual(a['status'],'CONDITIONAL_DATED_DIAGNOSTIC_ONLY')
        rows=ordered(late_payouts(30)+dated.ordered([(31,dated.action('REFUND',order_id='b',amount=1250))]))
        a=dated.timeline(dated.model(rows,goal=goal()))
        self.assertEqual(a['at_objective_deadline']['cleared_distinct_unrefunded_payers'],2)
        self.assertEqual(a['final']['cleared_distinct_unrefunded_payers'],1)
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')

    def test_bridge_reports_deadline_proof_missing_even_with_target_met(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=c.setup_case()
        p['preproof_work_contract']=dict(dated.TERMS,maximum_attempted_intakes=3)
        p['dated_work_contract']['events']=low_receipt_then_late_proof()
        r,a,link,_=c.run_case(s,p,goal(100,preproof_cap=500,starting_cash=500),refs,target)
        self.assertTrue(a['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])
        hold=link['work_at_risk_hold']
        self.assertEqual(hold['dated_status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertIn('objective deadline',hold['next_action'])
        self.assertFalse(r['execution_authorized'])
