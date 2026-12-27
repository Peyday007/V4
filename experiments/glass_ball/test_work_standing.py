"""Controlled E-2 costs, not observed transactions or authorizations."""
import unittest
from test_preproof_work_exposure import audit
from test_standing_cash import schedule
import test_dated_work_exposure as d
from test_work_deadline_proof import goal
import test_work_at_risk_fit_bridge as bridge

def model(st, events=None, g=None, terms=None, dated=True):
    extra={'standing_cost_contract':st}
    if dated:
        extra['dated_work_contract']={'scope':d.SCOPE,'events':d.two_orders() if events is None else events,
              'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}
    return audit(terms or d.TERMS,g or goal(),extra)[1]

class WorkStanding(unittest.TestCase):
    def test_already_committed_standing_cost_cannot_hide_from_caps(self):
        p=model(schedule(('standing',0,300)))
        en=p['conditional_preproof_work_audit']; t=d.timeline(p)
        self.assertEqual(en['maximum_preproof_commitment'],'599')
        self.assertEqual(en['maximum_no_payment_loss'],'589')
        self.assertEqual(en['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')
        self.assertEqual(t['maximum_committed_expense'],'599')
        self.assertEqual(t['peak_required_opening_cash'],'599')
        self.assertFalse(t['cash_backing_fits'])
        self.assertEqual(t['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        self.assertNotIn('standing_cost_contract',p['unassessed_proposal_fields'])
        self.assertFalse(p['execution_authorized'])

    def test_deferred_payment_reserved_from_day_zero_and_paid_once(self):
        p=model(schedule(('standing-a',0,100),('standing-b',29,200)),g=goal(preproof_cap=600,starting_cash=600))
        t=d.timeline(p)
        self.assertEqual(t['status'],'CONDITIONAL_DATED_DIAGNOSTIC_ONLY')
        self.assertEqual(t['peak_required_opening_cash'],'599')
        self.assertEqual(t['at_objective_deadline']['bank_cash_delta'],'1913')
        self.assertEqual(t['at_objective_deadline']['committed_expense'],'599')
        self.assertEqual(t['at_objective_deadline']['gross_cleared_net_refunds'],'2500')
        self.assertEqual(t['final']['standing_cost_spend'],'300')
        self.assertEqual(t['final']['standing_cost_outstanding'],'0')
        self.assertEqual([(r['day'],r['standing_payment_id'],r['amount']) for r in t['standing_payment_events']],
                         [(0,'standing-a','100'),(29,'standing-b','200')])
        self.assertFalse(t['execution_authorized'])

    def test_no_sales_and_no_events_still_pay_standing_at_deadline(self):
        p=model(schedule(('owed',30,300)),events=[],g=goal(preproof_cap=600,starting_cash=600))
        t=d.timeline(p)
        self.assertEqual(t['at_objective_deadline']['bank_cash_delta'],'-300')
        self.assertEqual(t['final']['retained_expense_commitments'],'57')
        self.assertEqual(t['peak_required_opening_cash'],'357')
        self.assertEqual(t['status'],'HOLD_DATED_WORK_UNRESOLVED')

    def test_incomplete_envelope_does_not_hide_definite_standing_breach(self):
        p=model(schedule(('owed',30,301)),terms=dict(d.TERMS,maximum_attempted_intakes=None),dated=False)
        e=p['conditional_preproof_work_audit']
        self.assertIsNone(e['maximum_preproof_commitment'])
        self.assertEqual(e['standing_cost_schedule_amount'],'301')
        self.assertEqual(e['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')

    def test_invalid_overlap_duplicate_and_horizon_rejected(self):
        for st in [None,schedule(('x',31,1)),schedule(('x',0,1),('x',1,1)),dict(schedule(('x',0,1)),scope='AMBIGUOUS')]:
            with self.subTest(st=st):
                p=model(st)
                self.assertEqual(p['verdict'],'INVALID')
                self.assertNotIn('conditional_dated_work_audit',p)

    def test_bridge_refuses_joint_breach_even_if_gross_target_met(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=c.setup_case()
        p['standing_cost_contract']=schedule(('standing',29,300))
        r,a,link,_=c.run_case(s,p,goal(),refs,target)
        self.assertEqual(link['work_at_risk_hold']['dated_status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        self.assertTrue(d.timeline(a)['conditional_objective_check']['target_met_on_declared_path'])
        self.assertFalse(r['execution_authorized'])
