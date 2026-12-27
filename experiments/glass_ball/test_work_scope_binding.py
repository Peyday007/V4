"""Archived E-2 terms with controlled objective labels, not new market proof."""
import unittest

import test_dated_work_exposure as dated
from test_preproof_work_exposure import audit, HISTORICAL, GOAL
import test_work_at_risk_fit_bridge as bridge
from test_plan_integration import invoke

# Controlled asserted market/date labels on original archived USD terms.
LOCAL={'currency':'USD','geography':'United States E-2 business-plan service','as_of':'2026-11-26'}
SCOPE=dict(LOCAL,evidence_not_before='2026-11-26')


def proposal(terms=dated.TERMS,local=LOCAL,*,timeline=True):
    p={'mechanism':'Archived pay-after-approval E-2 service','preproof_work_contract':terms}
    if local is not None:p['local_scope']=local
    if timeline:p['dated_work_contract']={'scope':dated.SCOPE,'events':dated.two_orders(),
        'minimum_paid_amount_per_order':1250,'capture_proof_deadline_day':14}
    return p


class WorkScopeBinding(unittest.TestCase):
    def assert_held(self,a,verdict,fields=None):
        self.assertEqual(a['verdict'],verdict)
        self.assertNotIn('conditional_preproof_work_audit',a)
        self.assertNotIn('conditional_dated_work_audit',a)
        self.assertFalse(a['execution_authorized'])
        self.assertFalse(a['commercially_supported'])
        if fields is not None:self.assertEqual(a['scope_contract']['mismatched_fields'],fields)

    def test_wrong_scope_is_not_arithmetic_on_e2_money(self):
        for field,value in [('currency','EUR'),('geography','France'),('as_of','2026-12-26')]:
            for missing_cash in (False,True):
                with self.subTest(field=field,missing_cash=missing_cash):
                    goal=dict(dated.G,target=2500,objective_scope=dict(SCOPE,**{field:value}))
                    if missing_cash:goal.pop('starting_cash')
                    _,a=audit(dated.TERMS,goal,proposal())
                    self.assert_held(a,'OBJECTIVE_SCOPE_MISMATCH',[field])

    def test_missing_scope_on_either_side_is_not_comparable(self):
        for g in (dict(dated.G,objective_scope=SCOPE),dict(GOAL,objective_scope=SCOPE)):
            with self.subTest(goal=g):
                _,a=audit(HISTORICAL,g,proposal(HISTORICAL,local=None,timeline=False))
                self.assert_held(a,'MISSING_LOCAL_SCOPE')
        for g in (dated.G,GOAL):
            _,a=audit(dated.TERMS,g,proposal())
            self.assert_held(a,'OBJECTIVE_SCOPE_REQUIRED')

    def test_matching_assertions_preserve_conditional_result_never_verify(self):
        g=dict(dated.G,target=2500,objective_scope=SCOPE)
        _,a=audit(dated.TERMS,g,proposal())
        _,legacy=audit(dated.TERMS,dict(dated.G,target=2500),proposal(local=None))
        self.assertEqual(a['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
        self.assertEqual(a['scope_contract']['status'],'ASSERTED_SCOPE_MATCH_NOT_VERIFIED')
        self.assertFalse(a['scope_contract']['verified'])
        self.assertNotIn('local_scope',a['unassessed_proposal_fields'])
        for field in ('conditional_preproof_work_audit','conditional_dated_work_audit'):
            self.assertEqual(a[field],legacy[field])
        self.assertTrue(a['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])
        self.assertFalse(a['execution_authorized'])

    def test_malformed_scope_refused_even_when_opening_cash_missing(self):
        _,a=audit(dated.TERMS,dict(GOAL,objective_scope=SCOPE),proposal(local=dict(LOCAL,currency='$')))
        self.assert_held(a,'INVALID')

    def test_overlapping_adverse_contract_refused_with_or_without_cash(self):
        for g in (dated.G,GOAL):
            q=dict(proposal(local=None),payer_adverse_contract={'scope':'declared but overlapping'})
            _,a=audit(dated.TERMS,g,q)
            self.assert_held(a,'INVALID')

    def test_candidate_review_cannot_turn_incomparable_dated_cash_into_fit(self):
        case=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=case.setup_case()
        p['local_scope']=LOCAL
        g['objective_scope']=dict(SCOPE,currency='EUR')
        r,a,link,_=case.run_case(s,p,g,refs,target)
        self.assert_held(a,'OBJECTIVE_SCOPE_MISMATCH',['currency'])
        self.assertNotIn('work_at_risk_hold',link)
        self.assertFalse(link['economic_input_verified'])
        self.assertIsNone(r['gb2_integration']['selected_plan'])
