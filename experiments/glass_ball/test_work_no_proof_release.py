"""Historical E-2 terms, controlled ordered counterfactuals; never real receipts."""
import unittest

import test_dated_work_exposure as dated
import test_work_at_risk_fit_bridge as bridge


def expansion(*events):
    rows=dated.two_orders()
    rows[11:11]=[dict(day=25,sequence=0,owner_minutes=0,**e) for e in events]
    for i,r in enumerate(rows):
        r['sequence']=i+1
    return rows


def zero_intake(order='c'):
    return dict(dated.intake(order,'buyer-'+order),work_ceiling=0,revision_round_limit=0,
                revision_cost_ceiling=0,fee_ceiling=0)


class NoHypotheticalRelease(unittest.TestCase):
    def check_breach(self,rows,reason):
        a=dated.timeline(dated.model(rows,goal=dict(dated.G,target=2500)))
        self.assertEqual(a['first_cleared_threshold']['day'],24)
        self.assertEqual(a['before_cleared_threshold_attempts'],2)
        self.assertTrue(a['before_cleared_threshold_cap_fits'])
        self.assertTrue(a['no_proof_release_cap_fits'])
        self.assertTrue(a['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        self.assertIn(reason,[v['reason'] for v in a['declared_preproof_term_violations']])
        self.assertFalse(a['execution_authorized'])
        return a

    def test_third_zero_cost_attempt_still_exceeds_intake_contract(self):
        a=self.check_breach(expansion(zero_intake()),
                            'INTAKE_EXCEEDS_DECLARED_BOUND_WITHOUT_PROOF_RELEASE')
        self.assertEqual(a['maximum_committed_expense'],'299')
        self.assertEqual(a['at_objective_deadline']['open_intakes'],['a','b','c'])

    def test_undeclared_expense_even_within_cap(self):
        a=self.check_breach(expansion(dated.action('OTHER_SPEND',amount=1)),
                            'UNDECLARED_OTHER_SPEND_WITHOUT_PROOF_RELEASE')
        self.assertEqual(a['maximum_committed_expense'],'300')

    def test_refund_reversal_does_not_reset_total_attempt_count(self):
        rows=expansion(zero_intake(),dated.action('REFUND',order_id='b',amount=1250),
                       zero_intake('d'))
        a=dated.timeline(dated.model(rows))
        self.assertEqual(a['before_cleared_threshold_attempts'],3)
        self.assertEqual(a['proof_reversal_events'],[{'day':25,'sequence':13}])
        self.assertEqual([v['sequence'] for v in a['declared_preproof_term_violations']],[12,14])
        self.assertEqual(a['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')

    def test_after_reversal_attempts_in_cleared_interval_still_count(self):
        rows=expansion(zero_intake(),dated.action('REFUND',order_id='b',amount=1250),
                       zero_intake('d'))
        a=dated.timeline(dated.model(rows,terms=dict(dated.TERMS,maximum_attempted_intakes=3)))
        self.assertEqual(a['before_cleared_threshold_attempts'],3)
        self.assertEqual(a['declared_preproof_term_violations'],[{
            'day':25,'sequence':14,'reason':'INTAKE_EXCEEDS_DECLARED_BOUND_WITHOUT_PROOF_RELEASE'}])

    def test_each_bound_survives_hypothetical_clearance(self):
        for key,value in [('work_ceiling',111),('revision_round_limit',3),
                          ('revision_cost_ceiling',4),('fee_ceiling',6)]:
            with self.subTest(key=key):
                rows=expansion(dict(zero_intake(),**{key:value}))
                a=dated.timeline(dated.model(rows,terms=dict(dated.TERMS,maximum_attempted_intakes=3)))
                self.assertEqual(a['declared_preproof_term_violations'],[{
                    'day':25,'sequence':12,'reason':'INTAKE_EXCEEDS_DECLARED_BOUND_WITHOUT_PROOF_RELEASE'}])

    def test_within_original_declared_contract_no_false_breach(self):
        rows=expansion(zero_intake())
        a=dated.timeline(dated.model(rows,terms=dict(dated.TERMS,maximum_attempted_intakes=3),
                                    goal=dict(dated.G,starting_cash=500,preproof_cap=500)))
        self.assertEqual(a['declared_preproof_term_violations'],[])
        self.assertTrue(a['before_cleared_threshold_cap_fits'])
        self.assertTrue(a['no_proof_release_cap_fits'])
        self.assertEqual(a['status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertFalse(a['execution_authorized'])

    def test_candidate_authentication_does_not_hide_contract_breach(self):
        case=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=case.setup_case()
        p['dated_work_contract']['events']=expansion(zero_intake())
        r,item,link,_=case.run_case(s,p,g,refs,target)
        self.assertTrue(item['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertEqual(link['work_at_risk_hold']['status'],'HOLD_LOCAL_WORK_AT_RISK_LIMIT_OR_CONTRACT_BREACH')
        self.assertEqual(link['work_at_risk_hold']['declared_preproof_term_violations'][0]['reason'],
                         'INTAKE_EXCEEDS_DECLARED_BOUND_WITHOUT_PROOF_RELEASE')
        self.assertFalse(r['execution_authorized'])
