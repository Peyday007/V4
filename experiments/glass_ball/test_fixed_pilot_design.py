"""Controlled fixed-cohort pilot diagnostics; no actual observations or permission."""
import copy,os,unittest
from pathlib import Path
from decimal import Decimal as D
from test_scalar_delivery import proposal,goal,audit
from test_plan_integration import invoke,fixture
from test_structural import GOAL,OLD
from test_fit_admission_prerequisites import scoped_fit
from test_plan_review_response import synthetic_pass_shape
import plan_integration as integration

SCOPE="FIXED_ELIGIBLE_COHORT_NO_REPLACEMENT_NO_RECEIPT_REUSE_NO_EARLY_GO"
def design(**kw):
    return dict(scope=SCOPE,sample_size=10,contact_schedule=[{'day':0,'contacts':5},{'day':1,'contacts':5}],
        observation_cutoff_day=8,review_day=9,max_committed_expense=260,
        minimum_paid_delivered_cleared=8,conversion_floor='0.3',one_sided_alpha='0.05',
        design_alternative_rate='0.9',minimum_power='0.8')|kw
def p(**kw):
    return proposal(setup_cost=0,contacts_per_day=5,capacity_per_day=5,market_sales=100,
                    reply_rate=.5,close_rate=.8,acquisition_cost_per_contact=1,
                    pilot_design_contract=design())|kw
def g(**kw):
    return goal(target=150,cap=1000,starting_cash=1000,preproof_cap=260,deadline_days=20)|kw
def get(raw=None,goal0=None):
    a=audit(p() if raw is None else raw,g() if goal0 is None else goal0)
    return a,a['conditional_execution_sequence']['proof_gate']['validation_experiment']

class FixedPilot(unittest.TestCase):
    def test_fixed_cohort_envelope_and_statistical_rule_not_permission(self):
        a,v=get()
        self.assertEqual(v['status'],'BOUNDED_DESIGN_CONDITIONAL_NOT_AUTHORIZED')
        b=v['fixed_design_audit']
        self.assertTrue(b['fits'])
        self.assertEqual(b['sample_size'],10)
        self.assertEqual(D(b['maximum_all_outcome_commitment']),260)
        self.assertEqual(D(b['zero_conversion_commitment']),10)
        self.assertTrue(b['statistical_rule']['alpha_fits'])
        self.assertTrue(b['statistical_rule']['power_fits'])
        self.assertFalse(b['statistical_rule']['independence_verified'])
        self.assertFalse(v['proof_released']);self.assertFalse(a['execution_authorized'])
    def test_review_recomputes_pilot_and_refuses_tampered_design(self):
        a,v=get()
        self.assertTrue(integration.matching_pilot_design(g(),a))
        altered=copy.deepcopy(a)
        altered['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']['maximum_all_outcome_commitment']='0'
        self.assertFalse(integration.matching_pilot_design(g(),altered))
        self.assertIn('BOUNDED_FIXED_PILOT_DESIGN',integration.fit_admission_prerequisites(g(),altered)['missing_declared_inputs'])
    def test_exact_scoped_funded_fit_still_demands_authentication(self):
        from planning import DELIVERY_SCOPE,CONTACT_COST_SCOPE
        s,p0,g0,_=scoped_fit()
        p0.update(collection_days=1,delivery_contract={'scope':DELIVERY_SCOPE,'acceptance_lag_days':0,
            'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':1},
            acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=0,
            pilot_design_contract=design(sample_size=2,contact_schedule=[{'day':0,'contacts':2}],
                observation_cutoff_day=2,review_day=3,max_committed_expense=1240,
                minimum_paid_delivered_cleared=2,conversion_floor='0.2',design_alternative_rate='0.95'))
        req=invoke(s,[p0],g0)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertTrue(req['fit_admission_prerequisites']['declared_inputs_complete'])
        self.assertFalse(req['fit_admission_prerequisites']['can_admit'])
        out=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(out['valid_response']);self.assertFalse(out['objective_fit_verified'])
        forged=copy.deepcopy(req)
        a=forged['review_dossier']['objective_plan_audit']
        v=a['conditional_execution_sequence']['proof_gate']['validation_experiment']
        v['fixed_design_audit']['maximum_all_outcome_commitment']='0'
        forged['validation_experiment']=v
        forged['conditional_audit_sha256']=integration.fingerprint(a)
        forged['conditional_sequence_sha256']=integration.fingerprint(a['conditional_execution_sequence'])
        forged['fit_admission_prerequisites']=integration.fit_admission_prerequisites(g0,a)
        forged['fingerprint']=integration.fingerprint({k:v for k,v in forged.items() if k!='fingerprint'})
        self.assertFalse(integration.validate_plan_review_response(forged,synthetic_pass_shape(forged))['valid_response'])
    def test_full_success_cost_not_merely_assumed_conversion(self):
        for gg,pp in [(g(preproof_cap=259),p()),(g(starting_cash=259),p()),
                      (g(),p(pilot_design_contract=design(max_committed_expense=259)))]:
            a,v=get(pp,gg)
            self.assertFalse(v['fixed_design_audit']['fits'])
            self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
            self.assertEqual(v['status'],'REVISE_FIXED_COHORT_PILOT')
    def test_cutoff_checks_delayed_clearance_and_capacity(self):
        for pp in [p(pilot_design_contract=design(observation_cutoff_day=7)),
                   p(capacity_per_day=4),p(market_sales=9),
                   p(pilot_design_contract=design(review_day=20))]:
            a,v=get(pp,g())
            self.assertFalse(v['fixed_design_audit']['fits'])
    def test_underpowered_or_false_positive_rule_does_not_fit(self):
        for d in [design(minimum_paid_delivered_cleared=3),design(minimum_paid_delivered_cleared=10),
                  design(conversion_floor='0.00001')]:
            a,v=get(p(pilot_design_contract=d),g())
            self.assertFalse(v['fixed_design_audit']['fits'])
    def test_malformed_or_censored_design_refuses(self):
        bad=[design(sample_size=11),design(contact_schedule=[{'day':0,'contacts':5},{'day':0,'contacts':5}]),
             design(one_sided_alpha=True),design(extra=1),design(sample_size=True)]
        for d in bad:
            a=audit(p(pilot_design_contract=d),g())
            self.assertEqual(a['verdict'],'INVALID')
        a=audit(p(customer_prepay=True),g());self.assertEqual(a['verdict'],'INVALID')
    def test_legacy_actual_failure_cannot_get_pilot_or_authority(self):
        from test_structural import StructuralTest
        a=StructuralTest().invoke(GOAL,[OLD])['proposals'][0]
        self.assertFalse(a['execution_authorized'])
        self.assertEqual(a['conditional_cash']['settled_sales'],0)
        self.assertNotIn('fixed_design_audit',a['conditional_execution_sequence']['proof_gate']['validation_experiment'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_real_ledger_stays_unqualified_with_controlled_pilot(self):
        a=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p()],g())
        self.assertEqual(a['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(a['gb2_integration']['selected_plan'])
        self.assertFalse(a['execution_authorized'])

if __name__=='__main__': unittest.main()
