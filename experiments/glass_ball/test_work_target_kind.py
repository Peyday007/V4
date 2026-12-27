"""Original E-2 target wording is not unambiguous accounting authority."""
import unittest

import test_dated_work_exposure as dated
import test_work_at_risk_fit_bridge as bridge


def missing_type(goal,explicit_null=False):
    result=dict(goal)
    if explicit_null:result['target_kind']=None
    else:result.pop('target_kind')
    return result


class WorkTargetKind(unittest.TestCase):
    def test_missing_target_kind_keeps_cash_math_but_no_target_comparison(self):
        rows=dated.two_orders()
        g=dict(dated.G,target=2500)
        gross=dated.timeline(dated.model(rows,goal=g))
        net=dated.timeline(dated.model(rows,goal=dict(g,target_kind='net_cash')))
        self.assertTrue(gross['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(gross['conditional_objective_check']['amount'],'2500')
        self.assertFalse(net['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(net['conditional_objective_check']['amount'],'-299')
        for explicit_null in (False,True):
            with self.subTest(explicit_null=explicit_null):
                a=dated.timeline(dated.model(rows,goal=missing_type(g,explicit_null)))
                m=a['conditional_objective_check']
                self.assertIsNone(m['target_kind'])
                self.assertIsNone(m['metric'])
                self.assertIsNone(m['amount'])
                self.assertIsNone(m['target_met_on_declared_path'])
                self.assertIn('TARGET_KIND_REQUIRED',m['authority'])
                for key in ('at_objective_deadline','final','maximum_committed_expense','peak_required_opening_cash',
                            'proof_threshold_basis','first_cleared_threshold','events'):
                    self.assertEqual(a[key],gross[key])
                self.assertFalse(a['execution_authorized'])

    def test_missing_target_kind_cannot_clear_fully_closed_conditional_path(self):
        from planning import OWNER_TIME_SCOPE
        rows=dated.two_orders()
        for r in rows[-2:]:r['day']=30
        for i in (1,3):rows[i]['close_not_before_day']=30
        g=dict(dated.G,target=2500,owner_time_budget={'scope':OWNER_TIME_SCOPE,
                'total_remaining_minutes':0,'available_minutes_by_day':[0]*31})
        complete=dated.timeline(dated.model(rows,goal=g))
        self.assertEqual(complete['status'],'CONDITIONAL_DATED_DIAGNOSTIC_ONLY')
        a=dated.timeline(dated.model(rows,goal=missing_type(g)))
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertIsNone(a['conditional_objective_check']['target_met_on_declared_path'])

    def test_ambiguous_goal_wording_does_not_select_net_or_gross(self):
        for text in ('Collect $10,000 net of refunds in 30 days','Collect customer payments in 30 days'):
            a=dated.timeline(dated.model(dated.two_orders(),goal=missing_type(dict(dated.G,objective=text,target=2500))))
            self.assertIsNone(a['conditional_objective_check']['target_kind'])
            self.assertIsNone(a['conditional_objective_check']['target_met_on_declared_path'])

    def test_independent_candidate_review_not_a_missing_objective_metric(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=c.setup_case()
        r,a,link,_=c.run_case(s,p,missing_type(g),refs,target)
        self.assertIn('target_kind',r['missing_objective_inputs'])
        self.assertEqual(link['work_at_risk_hold']['status'],'HOLD_LOCAL_WORK_AT_RISK_DECLARATIONS_OR_MODEL')
        self.assertIsNone(link['work_at_risk_hold']['conditional_objective_check']['target_met_on_declared_path'])
        self.assertFalse(r['execution_authorized'])

    def test_definite_cap_breach_not_masked_by_missing_metric(self):
        a=dated.timeline(dated.model(dated.two_orders(),goal=missing_type(dict(dated.G,preproof_cap=298))))
        self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        self.assertFalse(a['no_proof_release_cap_fits'])
        self.assertIsNone(a['conditional_objective_check']['target_met_on_declared_path'])
