"""Controlled threshold arithmetic, not commercially verified outcomes."""
import copy
import unittest
from unittest.mock import patch
from decimal import Decimal as D
from test_fixed_pilot_design import p,g,get
from test_whole_plan_recovery import complete_fixture,case,projection
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
import qualification
import plan_integration as pi

def low_rate_fixture():
    s,proposal,goal,refs,_,key=complete_fixture()
    proposal['reply_rate']=.001
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        out=invoke(s,proposal,goal,refs)
    t=out['proposals'][0]['gb2_binding']['protected_plan_review_request']
    return s,proposal,goal,refs,t,key

class FixedPathAuthority(unittest.TestCase):
    def test_fixed_threshold_not_overridden_by_generic_assumptions(self):
        a,v=get(p(reply_rate=.1,close_rate=.5),g(target=400))
        self.assertEqual(D(a['conditional_cash']['net_cash']),215)
        self.assertFalse(a['conditional_cash']['meets_target'])
        j=v['fixed_design_audit']['joined_threshold_path']
        self.assertTrue(j['fits']);self.assertEqual(D(j['net_cash']),590)
        self.assertEqual(D(j['all_contact_unit_cost_sensitivity']['net_cash']),540)
        self.assertEqual(a['verdict'],'CONDITIONAL_ARITHMETIC_PASS')
        plan=a['conditional_operating_plan'];o=plan['modeled_outcome']
        self.assertEqual(plan['status'],'CONDITIONAL_FEASIBLE_PENDING_EVIDENCE')
        self.assertTrue(o['meets_target']);self.assertEqual(D(o['net_cash']),590)
        self.assertEqual(o['settled_sales'],8)
        self.assertFalse(o['generic_comparators_not_fixed_plan']['meets_target'])
        self.assertFalse(a['execution_authorized']);self.assertFalse(j['observations_verified'])
    def test_stress_scale_and_material_flag_not_erased(self):
        for t,strict,stress in [(540,True,True),(590,True,False),(591,False,False),(800,False,False)]:
            a,v=get(p(reply_rate=.1,close_rate=.5),g(target=t))
            o=a['conditional_operating_plan']['modeled_outcome']
            self.assertEqual(o['no_proof_release_meets_target'],strict)
            self.assertEqual(o['stress_meets_target'],stress)
            self.assertFalse(a['execution_authorized'])
            if not strict:self.assertEqual(a['conditional_operating_plan']['status'],'HYPOTHETICAL_PROOF_RELEASE_REQUIRED')
        a,_=get(p(reply_rate=.9,close_rate=.5),g(target=400))
        self.assertIn('UNVERIFIED_MAJORITY_REPLY',[f['code'] for f in a['flags']])
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        a,_=get(p(reply_rate=.1,close_rate=.5),g(target=400,preproof_cap=259))
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
    def test_exact_review_path_does_not_accept_aggregate(self):
        f=low_rate_fixture();t=f[4]
        self.assertEqual(t['review_purpose'],'WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY')
        a=t['current_request']['review_dossier']['objective_plan_audit']
        self.assertFalse(a['conditional_cash']['meets_target'])
        self.assertTrue(pi.matching_pilot_design(f[2],a))
        run,m=case(f,ACTUAL_AGGREGATE,all_receipts=True)
        b,q=projection(run(m))
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertFalse(q['execution_authorized']);self.assertFalse(q['whole_plan_review_verified'])
        # Altering only the reported outcome cannot move the actual fixed design.
        forged=copy.deepcopy(a)
        forged['conditional_operating_plan']['modeled_outcome']['net_cash']='999999'
        self.assertFalse(pi.matching_pilot_design(f[2],forged))

if __name__=='__main__':unittest.main()
