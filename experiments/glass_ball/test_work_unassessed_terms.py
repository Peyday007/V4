"""Controlled E-2 archive amounts: unresolved additional declarations are not a full budget."""
import unittest
from test_preproof_work_exposure import audit, GOAL
from test_work_contract_overlap import DATED
from test_work_deadline_proof import goal
import test_dated_work_exposure as d
import test_work_at_risk_fit_bridge as bridge


class WorkUnassessedTerms(unittest.TestCase):
    def test_declared_tax_is_not_silently_omitted_from_dated_feasibility(self):
        for mode in ('collected_cash','net_cash'):
            with self.subTest(mode=mode):
                g=goal(2000,target_kind=mode)
                _,base=audit(d.TERMS,g,{'dated_work_contract':DATED})
                _,p=audit(d.TERMS,g,{'dated_work_contract':DATED,'tax_liability':300})
                a=p['conditional_preproof_work_audit']
                t=p['conditional_dated_work_audit']
                self.assertEqual(p['unmodeled_proposal_terms'],{'tax_liability':300})
                self.assertEqual(a['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
                self.assertEqual(a['maximum_preproof_commitment'],'299')
                self.assertIsNone(a['preproof_cap_fits'])
                self.assertEqual(t['status'],'HOLD_DATED_WORK_UNRESOLVED')
                self.assertEqual(t['events'],base['conditional_dated_work_audit']['events'])
                self.assertEqual(t['peak_required_opening_cash'],'299')
                self.assertIsNone(t['cash_backing_fits'])
                self.assertIsNone(t['conditional_objective_check']['target_met_on_declared_path'])
                self.assertIsNone(t['conditional_objective_check']['amount'])
                self.assertEqual(t['conditional_objective_check']['modeled_subset_amount'],
                    base['conditional_dated_work_audit']['conditional_objective_check']['amount'])
                self.assertFalse(p['execution_authorized'])

    def test_definite_modeled_breach_remains_visible(self):
        _,p=audit(d.TERMS,goal(preproof_cap=298),{'dated_work_contract':DATED,'tax_liability':300})
        t=p['conditional_dated_work_audit']
        self.assertEqual(t['status'],'HOLD_DATED_LIMIT_OR_CONTRACT_BREACH')
        self.assertFalse(t['no_proof_release_cap_fits'])
        self.assertIsNone(t['conditional_objective_check']['target_met_on_declared_path'])
        self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH')

    def test_unknown_declaration_including_null_holds_without_imputing_cost(self):
        for extra in ({'chargeback_reserve':None},{'new_supplier_obligation':{'amount':300}}):
            _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED,**extra})
            self.assertEqual(p['unmodeled_proposal_terms'],extra)
            self.assertEqual(p['conditional_dated_work_audit']['status'],'HOLD_DATED_WORK_UNRESOLVED')
        _,p=audit(d.TERMS,dict(GOAL,starting_cash=300),{'tax_liability':300,'price':1250})
        self.assertEqual(p['unassessed_proposal_fields'],['price','tax_liability'])
        self.assertEqual(p['conditional_preproof_work_audit']['maximum_preproof_commitment'],'299')
        self.assertEqual(p['conditional_preproof_work_audit']['status'],'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')

    def test_known_descriptor_metadata_does_not_impute_cost(self):
        _,p=audit(d.TERMS,goal(),{'dated_work_contract':DATED,'buyer':'hypothetical buyer',
            'offer':'hypothetical offer','acquisition':'route','fulfillment':'service','id':'test',
            'evidence_ids':[]})
        self.assertNotIn('unmodeled_proposal_terms',p)
        self.assertEqual(p['conditional_dated_work_audit']['status'],'CONDITIONAL_DATED_DIAGNOSTIC_ONLY')

    def test_bridge_distinguishes_unmodeled_terms_from_missing_objective_kind(self):
        c=bridge.WorkAtRiskFitBridge()
        s,_,p,_,refs,target=c.setup_case()
        p['tax_liability']=300
        r,a,link,_=c.run_case(s,p,goal(),refs,target)
        hold=link['work_at_risk_hold']
        self.assertTrue(link['candidate_qualification_authenticated'])
        self.assertEqual(hold['dated_status'],'HOLD_DATED_WORK_UNRESOLVED')
        self.assertIn('tax_liability',hold['next_action'])
        self.assertNotIn('Declare whether',hold['next_action'])
        self.assertIsNone(hold['conditional_objective_check']['target_met_on_declared_path'])
        self.assertFalse(r['execution_authorized'])
