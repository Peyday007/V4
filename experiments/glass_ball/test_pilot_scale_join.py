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

    def test_failed_order_costs_expose_first_unsafe_commitment_not_just_final_net(self):
        # Controlled schedule: two unpaid pilot orders consume unit expense.
        # The original conditional path can otherwise commit 470 on day 11
        # under a 500 cap, forgetting those 50 of consumed reserves.
        a,v=get(p(),g(target=900,deadline_days=30,cap=500,starting_cash=260))
        joined=v['fixed_design_audit']['joined_threshold_path']
        self.assertTrue(joined['fits'])
        stress=joined['all_contact_unit_cost_sensitivity']
        self.assertFalse(stress['fits_cumulative_cap'])
        self.assertFalse(stress['chronological_commitment_fits'])
        self.assertEqual(stress['first_unsafe_commitment_day'],11)
        day=next(r for r in stress['scale_commitment_stress'] if r['contact_day']==11)
        self.assertEqual(D(day['previous_failed_unit_costs']),50)
        self.assertEqual(D(day['cumulative_expense_and_reservation']),520)
        self.assertEqual(day['breached_constraints'],['CUMULATIVE_COMMITMENT_CAP'])
        self.assertEqual(stress['decision'],'HOLD_RECONCILE_FAILED_COSTS_OR_REVISE')
        self.assertFalse(a['execution_authorized'])
        self.assertIn('failed_order_costs_and_obligations',a['plan_defensibility']['required_receipts'])
        self.assertFalse(a['plan_defensibility']['required_receipts']['failed_order_costs_and_obligations']['verified'])

    def test_failed_cost_stress_carries_forward_without_double_counting(self):
        _,v=get(p(),g(target=900,deadline_days=30,cap=1000,starting_cash=260))
        j=v['fixed_design_audit']['joined_threshold_path']; stress=j['all_contact_unit_cost_sensitivity']
        for row in stress['scale_commitment_stress']:
            day=row['contact_day']
            base=next(r for r in j['scale_contact_schedule'] if r['contact_day']==day)
            expected=50+sum((r['contacts']-r['conditional_cleared_units'])*25 for r in j['scale_contact_schedule'] if r['adverse_clearance_day']<=day)
            self.assertEqual(D(row['previous_failed_unit_costs']),expected)
            self.assertEqual(D(row['cumulative_expense_and_reservation']),D(base['cumulative_expense_and_reservation'])+expected)
            self.assertEqual(D(row['cash_backed_available']),D(base['cash_backed_available'])-expected)
        self.assertTrue(stress['chronological_commitment_fits'])
        self.assertFalse(stress['meets_target'])
        self.assertEqual(stress['decision'],'HOLD_RECONCILE_FAILED_COSTS_OR_REVISE')

    def test_full_cost_stress_can_pass_without_implying_permission(self):
        a,v=get()
        j=v['fixed_design_audit']['joined_threshold_path']; stress=j['all_contact_unit_cost_sensitivity']
        self.assertEqual(j['scale_contact_schedule'],[])
        self.assertEqual(D(stress['committed_expense']),260)
        self.assertEqual(D(stress['peak_full_reservation_exposure']),260)
        self.assertIsNone(stress['first_unsafe_commitment_day'])
        self.assertTrue(stress['meets_target'])
        self.assertEqual(stress['decision'],'LIMITED_STRESS_PASSES_UNVERIFIED')
        self.assertFalse(a['execution_authorized'])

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

    def test_pilot_alone_at_deadline_does_not_need_a_scale_window(self):
        raw=p(close_rate=.5,pilot_design_contract=design(review_day=20))
        for target in (150,540,590):
            gg=g(target=target,deadline_days=20)
            a,v=get(raw,gg); d=v['fixed_design_audit']; j=d['joined_threshold_path']
            self.assertTrue(d['fits'],d['failures'])
            self.assertEqual(j['scale_contact_schedule'],[])
            self.assertEqual(D(j['net_cash']),590)
            self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_FEASIBLE_PENDING_EVIDENCE')
            self.assertTrue(integration.matching_pilot_design(gg,a))
            self.assertFalse(a['execution_authorized'])
        a,v=get(raw,g(target=591,deadline_days=20))
        d=v['fixed_design_audit']
        self.assertFalse(d['fits'])
        self.assertIn('NO_POST_REVIEW_SCALE_WINDOW',d['failures'])
        self.assertIn('TARGET_UNREACHED_AT_DECLARED_FLOOR_IN_JOINED_POLICY',d['failures'])
        for gg in (g(preproof_cap=259),g(starting_cash=259)):
            a,v=get(raw,gg)
            self.assertFalse(v['fixed_design_audit']['fits'])
            self.assertFalse(a['execution_authorized'])

    def test_scalar_stop_or_not_run_still_requires_deadline_reconciliation(self):
        gg=g(target=900,deadline_days=30);a,_=get(p(),gg)
        stages={x['id']:x for x in a['conditional_operating_plan']['stages']}
        review=stages['proof_review']; final=stages['reconcile']; scale=stages['scale']
        self.assertEqual(review['depends_on'],[])
        self.assertIn('NO_SUCCESS_PREREQUISITE',review['resolution_rule'])
        self.assertIn('NOT_RUN',review['required_resolutions_by_pilot_branch'])
        self.assertIn('STOPPED_OR_BELOW_THRESHOLD',review['required_resolutions_by_pilot_branch'])
        self.assertIn('CENSORED_OR_UNRECONCILED',review['required_resolutions_by_pilot_branch'])
        self.assertNotIn('requires',review)
        self.assertIn('authenticated_independent_review',review['go_requires'])
        self.assertIn('explicit_owner_authorization',review['go_requires'])
        self.assertEqual(scale['conditional_dependency_on_review_decision'],'SCALE_AUTHORIZED')
        self.assertEqual(final['depends_on'],['proof_review'])
        self.assertEqual(final['required_resolutions_by_review_branch']['STOP_OR_HOLD'],['record_scale_not_authorized_or_not_run','reconcile_all_incurred_pilot_obligations'])
        self.assertFalse(a['execution_authorized'])
        for key,field,val in [('proof_review','depends_on',['clearance']),('proof_review','go_requires',[]),
                              ('scale','conditional_dependency_on_review_decision','STOP_OR_HOLD'),
                              ('reconcile','depends_on',['scale'])]:
            corrupted=copy.deepcopy(a)
            row=next(x for x in corrupted['conditional_operating_plan']['stages'] if x['id']==key)
            row[field]=val
            self.assertFalse(integration.matching_pilot_design(gg,corrupted),(key,field))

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
        self.assertTrue(j['owner_time']['fits'])
        self.assertLessEqual(j['owner_time']['total_minutes'],80)
        self.assertIn('JOINED_OWNER_TIME_LIMITED_SCALE',j['failures'])
        self.assertFalse(d['fits'])

    def test_operating_stage_cannot_claim_early_scale_or_change_cohort(self):
        gg=g(target=900,deadline_days=30);a,v=get(p(),gg)
        self.assertTrue(integration.matching_pilot_design(gg,a))
        plan=a['conditional_operating_plan']
        steps={r['id']:r for r in plan['stages']}
        self.assertEqual(steps['acquisition']['modelled_contacts'],10)
        self.assertEqual(steps['clearance']['conditional_window_days'],[4,8])
        self.assertEqual(steps['proof_review']['conditional_review_day'],9)
        self.assertEqual(steps['reconcile']['depends_on'],['proof_review'])
        self.assertEqual(steps['reconcile']['required_resolutions_by_review_branch']['SCALE_AUTHORIZED'],['record_scale_terminal_outcomes_and_all_obligations'])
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
