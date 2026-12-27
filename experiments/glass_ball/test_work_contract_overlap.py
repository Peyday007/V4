"""Controlled E-2 historical terms with incompatible additional model assertions."""
import unittest
from planning import OWNER_LABOR_SCOPE, CONTACT_COST_SCOPE
from test_preproof_work_exposure import audit, GOAL
from test_work_deadline_proof import goal
import test_dated_work_exposure as d
import test_work_at_risk_fit_bridge as bridge

LABOR={'scope':OWNER_LABOR_SCOPE,'fixed_minutes_by_day':[{'day':0,'minutes':60}],
       'minutes_per_contact':0,'minutes_per_booking':0,'minutes_per_acceptance':0,'minutes_per_clearance':0}
DATED={'scope':d.SCOPE,'events':d.two_orders(),'minimum_paid_amount_per_order':1250,
       'capture_proof_deadline_day':14}

class WorkContractOverlap(unittest.TestCase):
    def test_zero_minutes_does_not_pass_with_explicit_all_owner_work(self):
        for g in (goal(),GOAL):
            with self.subTest(g=g):
                _,p=audit(d.TERMS,g,{'dated_work_contract':DATED,'owner_labor_contract':LABOR})
                self.assertEqual(p['verdict'],'UNMODELED_TERMS')
                self.assertEqual(p['unmodeled_terms'],['owner_labor_contract'])
                self.assertNotIn('conditional_dated_work_audit',p)
                self.assertNotIn('conditional_preproof_work_audit',p)
                self.assertFalse(p['execution_authorized'])

    def test_scope_of_other_explicit_operational_contracts_is_not_implicitly_disjoint(self):
        variants=[{'acquisition_cost_per_contact':60,'acquisition_cost_scope':CONTACT_COST_SCOPE},
                  {'delivery_contract':{'scope':'explicit delivery'}},
                  {'batch_contract':{'scope':'explicit batch'}},
                  {'recurring_contract':{'scope':'explicit renewal'}},
                  {'pilot_design_contract':{'scope':'explicit fixed cohort'}},
                  {'owner_labor_contract':None}]
        for extra in variants:
            with self.subTest(extra=extra):
                _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED,**extra})
                self.assertEqual(p['verdict'],'UNMODELED_TERMS')
                self.assertEqual(p['unmodeled_terms'],sorted(extra))
                self.assertNotIn('conditional_dated_work_audit',p)
                self.assertFalse(p['execution_authorized'])

    def test_candidate_authenticated_pass_does_not_override_unmodeled_work(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,g,refs,target=c.setup_case()
        p['owner_labor_contract']=LABOR
        r,a,link,_=c.run_case(s,p,goal(),refs,target)
        self.assertEqual(a['verdict'],'UNMODELED_TERMS')
        self.assertNotIn('work_at_risk_hold',link)
        self.assertFalse(r['execution_authorized'])

    def test_absent_conflicts_retains_conditional_work_only(self):
        _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED})
        self.assertEqual(p['verdict'],'PREPROOF_WORK_DIAGNOSTIC_ONLY')
        self.assertEqual(p['conditional_dated_work_audit']['status'],'CONDITIONAL_DATED_DIAGNOSTIC_ONLY')
        self.assertFalse(p['execution_authorized'])
