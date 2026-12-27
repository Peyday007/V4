"""Do not silently give scalar monetary/operating declarations reference-only scope."""
import unittest
from test_preproof_work_exposure import audit
from test_work_deadline_proof import goal
from test_work_contract_overlap import DATED
import test_dated_work_exposure as d
import test_work_at_risk_fit_bridge as bridge


class WorkScalarRole(unittest.TestCase):
    def test_setup_cost_conflict_and_other_scalar_terms_hold(self):
        for extra in ({'setup_cost':600},{'cost_per_sale':600},{'price':1250},
                      {'inventory_required':True},{'market_sales':None},{'customer_prepay':False}):
            with self.subTest(extra=extra):
                _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED,**extra})
                self.assertEqual(p['unmodeled_proposal_terms'],extra)
                self.assertEqual(p['conditional_preproof_work_audit']['maximum_preproof_commitment'],'299')
                self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
                t=p['conditional_dated_work_audit']
                self.assertEqual(t['status'],'HOLD_DATED_WORK_UNRESOLVED')
                self.assertEqual(t['conditional_objective_check']['modeled_subset_amount'],'2500')
                self.assertIsNone(t['conditional_objective_check']['target_met_on_declared_path'])
                self.assertFalse(p['execution_authorized'])

    def test_zero_scalar_amount_is_not_an_authenticated_scope_declaration(self):
        _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED,'setup_cost':0})
        self.assertEqual(p['unmodeled_proposal_terms'],{'setup_cost':0})
        self.assertIsNone(p['conditional_dated_work_audit']['conditional_objective_check']['target_met_on_declared_path'])

    def test_authenticated_packet_label_match_does_not_scope_scalar_ledger(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=c.setup_case()
        p['setup_cost']=600
        r,a,link,_=c.run_case(s,p,goal(),refs,target)
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertEqual(link['work_at_risk_hold']['dated_status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertIn('setup_cost',link['work_at_risk_hold']['next_action'])
        self.assertFalse(r['execution_authorized'])
