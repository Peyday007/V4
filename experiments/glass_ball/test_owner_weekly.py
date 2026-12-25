"""Explicit net weekly time groups, controlled schedules not observed labor."""
import copy
import os
from pathlib import Path
import unittest
from test_owner_time import g,p,audit
from test_plan_integration import fixture,invoke
from test_structural import GOAL, OLD


def windows(*rows):
    return [{'start_day':a,'end_day':b,'remaining_minutes':c} for a,b,c in rows]


def add(gg,ws):
    gg=copy.deepcopy(gg);gg['owner_time_budget']['weekly_windows']=ws;return gg

class OwnerWeekly(unittest.TestCase):
    def test_weekly_limit_is_separate_from_total_and_daily(self):
        # 70 minutes total already passes daily and total. Partial fixed
        # week remaining 69 may not be replenished by another week.
        blocked=audit(p(),add(g(),windows((0,4,69))))
        b=blocked['conditional_owner_time_audit']['base']
        self.assertEqual(b['total_minutes'],70)
        self.assertFalse(b['total_limit_exceeded']);self.assertFalse(b['daily_limit_exceeded'])
        self.assertFalse(b['fits']);self.assertEqual(b['weekly_limit_exceeded'],[0])
        self.assertEqual(b['weekly_usage'],[{'start_day':0,'end_day':4,'used_minutes':70,'remaining_minutes':69}])
        self.assertTrue(blocked['conditional_cash']['meets_target'])
        self.assertEqual(blocked['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        ok=audit(p(),add(g(),windows((0,4,70))))
        self.assertTrue(ok['conditional_owner_time_audit']['base']['fits'])
        self.assertFalse(ok['execution_authorized'])
    def test_exact_week_boundary_no_transfer_or_partial_proration(self):
        gg=g(deadline_days=9);gg['owner_time_budget'].update(total_remaining_minutes=100,available_minutes_by_day=[100]*10)
        pp=p();pp['owner_labor_contract']['fixed_minutes_by_day'].append({'day':7,'minutes':5})
        b=audit(pp,add(gg,windows((0,1,39),(2,8,100),(9,9,100))))['conditional_owner_time_audit']['base']
        self.assertFalse(b['fits']);self.assertEqual(b['weekly_limit_exceeded'],[0])
        self.assertEqual([x['used_minutes'] for x in b['weekly_usage']],[40,35,0])
        b=audit(pp,add(gg,windows((0,1,40),(2,8,35),(9,9,0))))['conditional_owner_time_audit']['base']
        self.assertTrue(b['fits'])
    def test_invalid_uncovered_overlapped_or_short_interior_windows_refuse(self):
        gg=g(deadline_days=9);gg['owner_time_budget'].update(available_minutes_by_day=[100]*10)
        for ws in ([],windows((0,3,100),(5,9,100)),windows((0,4,100),(4,9,100)),
                   windows((0,7,100),(8,9,100)),windows((0,1,100),(2,4,100),(5,9,100)),
                   windows((0,6,100)),windows((0,6,-1),(7,9,100)),windows((0,6,10081),(7,9,100))):
            rr=invoke(fixture()[0],[p()],add(gg,ws))
            self.assertEqual(rr['verdict'],'INVALID_OWNER_TIME_BUDGET',ws)
            self.assertFalse(rr['proposals'])
    def test_review_bound_to_exact_week_window_and_blocking_fit(self):
        s,_,bound=fixture();src=p()
        bound.update({k:v for k,v in src.items() if k not in ('mechanism','buyer','offer','acquisition','fulfillment','price','cost_per_sale','fee_rate')})
        bound.update(reply_rate=.5,close_rate=.5,contacts_per_day=4)
        gg=g(target=200,cap=2000,starting_cash=2000,preproof_cap=2000)
        gg['owner_time_budget'].update(total_remaining_minutes=1000,available_minutes_by_day=[300]*5)
        a=invoke(s,[bound],add(gg,windows((0,4,200))))['proposals'][0]
        req=a['gb2_binding']['objective_fit_review_request']
        self.assertIn('owner_time',req['required_proofs'])
        changed=invoke(s,[bound],add(gg,windows((0,4,201))))['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertNotEqual(req['fingerprint'],changed['fingerprint'])
        blocked=invoke(s,[bound],add(gg,windows((0,4,1))))['proposals'][0]
        self.assertNotIn('objective_fit_review_request',blocked['gb2_binding'])
        self.assertFalse(blocked['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_real_ledger_and_historical_proposal_negative(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p()],add(g(),windows((0,4,70))))
        self.assertIsNone(r['gb2_integration']['selected_plan']);self.assertFalse(r['execution_authorized'])
        gg=dict(GOAL,owner_time_budget=dict(scope='REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY', total_remaining_minutes=60,available_minutes_by_day=[60]*31,
                 weekly_windows=windows((0,6,60),(7,13,60),(14,20,60),(21,27,60),(28,30,60))))
        a=invoke(fixture()[0],[OLD],gg)['proposals'][0]
        self.assertEqual(a['verdict'],'INVALID');self.assertNotIn('conditional_cash',a)
