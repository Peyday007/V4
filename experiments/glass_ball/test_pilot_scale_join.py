"""Controlled joined pilot/scale schedules, not actual results or funding."""
import copy, os, unittest
from decimal import Decimal as D
from pathlib import Path
from test_fixed_pilot_design import p,g,design,get
from test_plan_integration import invoke
import plan_integration as integration

class JoinedPilotScale(unittest.TestCase):
    def test_original_arithmetic_cannot_spend_before_fixed_review(self):
        raw=p(pilot_design_contract=design(review_day=15))
        a,v=get(raw,g(target=900,deadline_days=20))
        self.assertTrue(a['conditional_cash']['meets_target'])
        j=v['fixed_design_audit']['joined_threshold_path']
        self.assertFalse(j['fits'])
        self.assertFalse(v['fixed_design_audit']['fits'])
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertFalse(j['execution_authorized'])

    def test_threshold_pilot_then_distinct_scale_preserves_cash_and_review(self):
        a,v=get(p(),g(target=900,deadline_days=30))
        j=v['fixed_design_audit']['joined_threshold_path']
        self.assertTrue(j['fits'],j)
        self.assertEqual(j['pilot']['eligible_contacts'],10)
        self.assertEqual(j['pilot']['conditional_cleared_units'],8)
        self.assertEqual(D(j['pilot']['committed_expense']),210)
        self.assertEqual(D(j['pilot']['cleared_receipts']),800)
        self.assertTrue(j['scale_contact_schedule'])
        self.assertTrue(all(r['contact_day']>9 and r['adverse_clearance_day']<=30 for r in j['scale_contact_schedule']))
        self.assertEqual(sum(r['contacts'] for r in j['scale_contact_schedule']),j['scale_contacts'])
        self.assertEqual(j['cleared_units'],8+j['scale_cleared_units'])
        self.assertEqual(D(j['net_cash']),D(j['cleared_receipts'])-D(j['committed_expense']))
        self.assertGreaterEqual(D(j['net_cash']),900)
        self.assertTrue(all(D(r['cash_backed_available'])>=0 for r in j['scale_contact_schedule']))
        self.assertFalse(j['proof_released'])
        self.assertTrue(integration.matching_pilot_design(g(target=900,deadline_days=30),a))
        self.assertEqual(a['conditional_operating_plan']['modeled_outcome']['joined_threshold_path'],j)

    def test_no_discount_or_reuse_pilot_budget_or_market_capacity(self):
        raw=p(market_sales=11)
        a,v=get(raw,g(target=750,deadline_days=30))
        j=v['fixed_design_audit']['joined_threshold_path']
        self.assertFalse(j['fits'])
        self.assertLessEqual(j['scale_contacts'],1)
        a,v=get(p(),g(target=900,deadline_days=30,cap=300))
        j=v['fixed_design_audit']['joined_threshold_path']
        self.assertFalse(j['fits'])
        self.assertLessEqual(D(j['committed_expense']),300)
        self.assertFalse(a['execution_authorized'])

    def test_joined_audit_cannot_be_self_rehashed_into_fit(self):
        gg=g(target=900,deadline_days=30); a,v=get(p(),gg)
        self.assertTrue(integration.matching_pilot_design(gg,a))
        bad=copy.deepcopy(a)
        j=bad['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']['joined_threshold_path']
        j['net_cash']='999999'
        self.assertFalse(integration.matching_pilot_design(gg,bad))

    def test_joined_owner_time_not_separately_reusable(self):
        from test_owner_time import G_SCOPE,P_SCOPE
        raw=p(owner_labor_contract={'scope':P_SCOPE,'fixed_minutes_by_day':[],
              'minutes_per_contact':1,'minutes_per_booking':1,
              'minutes_per_acceptance':1,'minutes_per_clearance':1})
        gg=g(target=900,deadline_days=30,owner_time_budget={'scope':G_SCOPE,
             'total_remaining_minutes':80,'available_minutes_by_day':[100]*31})
        a,v=get(raw,gg)
        d=v['fixed_design_audit']
        self.assertTrue(d['owner_time']['fits'])
        j=d['joined_threshold_path']
        self.assertFalse(j['owner_time']['fits'])
        self.assertIn('JOINED_OWNER_TIME_ENVELOPE',j['failures'])
        self.assertFalse(d['fits'])

    def test_operating_stage_cannot_claim_early_scale_or_change_cohort(self):
        gg=g(target=900,deadline_days=30);a,v=get(p(),gg)
        self.assertTrue(integration.matching_pilot_design(gg,a))
        plan=a['conditional_operating_plan']
        steps={r['id']:r for r in plan['stages']}
        self.assertEqual(steps['acquisition']['modelled_contacts'],10)
        self.assertEqual(steps['clearance']['conditional_window_days'],[4,8])
        self.assertEqual(steps['proof_review']['conditional_review_day'],9)
        self.assertIn('scale',steps['reconcile']['depends_on'])
        steps['scale']['conditional_post_review_schedule'][0]['contact_day']=0
        self.assertFalse(integration.matching_pilot_design(gg,a))

    def test_old_fit_protocol_and_self_rehashed_stage_are_stale(self):
        from test_fit_admission_prerequisites import scoped_fit
        from test_plan_review_response import synthetic_pass_shape
        from planning import DELIVERY_SCOPE,CONTACT_COST_SCOPE
        s,q,gg,_=scoped_fit()
        q.update(collection_days=1,delivery_contract={'scope':DELIVERY_SCOPE,'acceptance_lag_days':0,
            'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':1},
            acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=0,
            pilot_design_contract=design(sample_size=2,contact_schedule=[{'day':0,'contacts':2}],
                observation_cutoff_day=2,review_day=3,max_committed_expense=1240,
                minimum_paid_delivered_cleared=2,conversion_floor='0.2',design_alternative_rate='0.95'))
        req=invoke(s,[q],gg)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertTrue(integration.validate_plan_review_response(req,synthetic_pass_shape(req))['valid_response'])
        bad=copy.deepcopy(req);bad['protocol']='gb1_objective_fit_review_v6'
        bad['fingerprint']=integration.fingerprint({k:v for k,v in bad.items() if k!='fingerprint'})
        self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(req))['valid_response'])
        bad=copy.deepcopy(req)
        a=bad['review_dossier']['objective_plan_audit'];plan=a['conditional_operating_plan']
        next(r for r in plan['stages'] if r['id']=='proof_review')['conditional_review_day']=0
        bad['conditional_audit_sha256']=integration.fingerprint(a)
        bad['fit_admission_prerequisites']=integration.fit_admission_prerequisites(gg,a)
        bad['fingerprint']=integration.fingerprint({k:v for k,v in bad.items() if k!='fingerprint'})
        self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unqualified_ledger_does_not_get_a_joined_plan(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p()],g(target=900,deadline_days=30))
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
