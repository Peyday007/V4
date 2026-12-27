"""Controlled archived E-2 amounts; objective-window capacity is not a future schedule."""
import unittest
from test_work_deadline_proof import goal
import test_dated_work_exposure as d
import test_work_at_risk_fit_bridge as bridge


def late_work(minutes=1, second=0):
    rows=d.two_orders()
    rows[-2]['owner_minutes']=minutes
    rows[-1]['owner_minutes']=second
    return rows


class LateOwnerCapacity(unittest.TestCase):
    def test_one_later_minute_is_unresolved_not_proved_infeasible(self):
        a=d.timeline(d.model(late_work(),goal=goal()))
        self.assertTrue(a['owner_time_check']['fits'])
        self.assertIsNone(a['owner_time_fits'])
        self.assertEqual(a['postdeadline_owner_minutes'],1)
        self.assertEqual(a['postdeadline_owner_capacity']['status'],'UNRESOLVED_OUTSIDE_DECLARED_WINDOW')
        self.assertEqual(a['postdeadline_owner_capacity']['minutes_by_day'],[{'day':37,'minutes':1}])
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertTrue(a['conditional_objective_check']['target_met_on_declared_path'])
        self.assertFalse(a['execution_authorized'])

    def test_physical_day_breach_not_hidden_by_missing_budget(self):
        for g in (goal(),d.G):
            a=d.timeline(d.model(late_work(1000,1000),goal=g))
            self.assertFalse(a['owner_time_fits'])
            self.assertEqual(a['physical_owner_day_violations'],[{'day':37,'minutes':2000}])
            self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        rows=d.two_orders()
        rows[1]['owner_minutes']=1000
        rows[2]['owner_minutes']=1000
        a=d.timeline(d.model(rows,goal=d.G))
        self.assertFalse(a['owner_time_fits'])
        self.assertEqual(a['physical_owner_day_violations'],[{'day':1,'minutes':2000}])

    def test_within_deadline_breach_still_definite(self):
        rows=late_work()
        rows[1]['owner_minutes']=1
        a=d.timeline(d.model(rows,goal=goal()))
        self.assertFalse(a['owner_time_check']['fits'])
        self.assertFalse(a['owner_time_fits'])
        self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')

    def test_bridge_requests_actual_future_capacity(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,_,refs,target=c.setup_case()
        p['dated_work_contract']['events']=late_work()
        r,a,link,_=c.run_case(s,p,goal(),refs,target)
        h=link['work_at_risk_hold']
        self.assertEqual(h['status'],'HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL')
        self.assertEqual(h['postdeadline_owner_capacity']['status'],'UNRESOLVED_OUTSIDE_DECLARED_WINDOW')
        self.assertIn('post-deadline',h['next_action'])
        self.assertFalse(r['execution_authorized'])
