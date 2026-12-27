"""Controlled objective cash constraints, no actual account or market outcomes."""
import copy
import unittest
from decimal import Decimal
from test_whole_plan_response import ready
from test_whole_plan_recovery import case,ACTUAL_AGGREGATE
from test_objective_funding import funded
from test_peak_funding import peaked
import plan_integration as integration
import planning

class NoActionComparator(unittest.TestCase):
    def objective(self,g):
        return planning.structural_guidance(g,None,{},lambda *a:False)['objective_contract']

    def test_no_new_commitment_preserves_existing_exposure_and_unavailable_capital(self):
        g=peaked(funded(),ceiling=40,existing=10)
        c=self.objective(g);b=integration.no_action_comparison(g,c)
        for k in ('new_plan_collected_cash','new_plan_committed_expense','new_plan_spend','new_plan_net_cash','new_plan_peak_funding'):
            self.assertEqual(Decimal(b[k]),0)
        self.assertEqual(Decimal(b['remaining_incremental_target_gap']),Decimal(c['target']))
        self.assertFalse(b['incremental_target_met'])
        self.assertEqual(Decimal(b['prior_goal_spent_snapshot']),20)
        self.assertEqual(Decimal(b['prior_goal_held_unpaid_snapshot']),30)
        self.assertEqual(Decimal(b['other_unavailable_cash_snapshot']),40)
        self.assertEqual(Decimal(b['deployable_starting_cash_snapshot']),30)
        self.assertEqual(Decimal(b['remaining_spending_cap_snapshot']),50)
        self.assertEqual(Decimal(b['remaining_preproof_cap_snapshot']),25)
        self.assertEqual(Decimal(b['existing_inflight_peak_funding_snapshot']),10)
        self.assertFalse(b['prior_commitment_release_assumed'])
        self.assertIsNone(b['actual_future_cash_balance'])
        self.assertFalse(b['existing_obligations_reconciled'])
        self.assertFalse(b['execution_authorized'])
        self.assertFalse(b['funding_verified'])

    def test_net_deployable_basis_not_double_subtracted_and_missing_funding_refused(self):
        g=funded(cash_basis=planning.NET_CASH_BASIS)
        del g['objective_funding_basis']['other_unavailable_cash_excluding_goal_held_unpaid']
        c=self.objective(g);b=integration.no_action_comparison(g,c)
        self.assertEqual(Decimal(b['deployable_starting_cash_snapshot']),100)
        self.assertIsNone(b['other_unavailable_cash_snapshot'])
        self.assertIsNone(b['existing_inflight_peak_funding_snapshot'])
        self.assertEqual(Decimal(b['prior_goal_held_unpaid_snapshot']),30)
        wrong=dict(c,starting_cash='999')
        with self.assertRaises(ValueError):integration.no_action_comparison(g,wrong)
        old=dict(g);old.pop('objective_funding_basis')
        with self.assertRaises(ValueError):integration.no_action_comparison(old,self.objective(old))

    def test_ready_whole_task_contains_comparison_and_real_aggregate_stays_held(self):
        f,run,m,o,q=ready()
        manifest=o['gb2_integration']['whole_plan_challenge_manifest']
        b=manifest['no_action_comparison']
        self.assertEqual(q['no_action_comparison'],b)
        self.assertTrue(integration.whole_plan_challenge_matches_inputs(manifest['fingerprint'],f[2],[f[1]],o))
        from whole_plan_review import request
        self.assertIsNone(request(dict(f[2],target='not-a-number'),[f[1]],o))
        tampered=copy.deepcopy(o)
        tampered['gb2_integration']['whole_plan_challenge_manifest']['no_action_comparison']['new_plan_net_cash']='50'
        self.assertFalse(integration.whole_plan_challenge_matches_inputs(manifest['fingerprint'],f[2],[f[1]],tampered))
        bad,recovery=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        held=bad(recovery,whole_request=True)
        self.assertIsNone(held['whole_review_request'])
        self.assertNotIn('no_action_comparison',held['current_result']['gb2_integration']['whole_plan_challenge_manifest'])

if __name__=='__main__':unittest.main()
