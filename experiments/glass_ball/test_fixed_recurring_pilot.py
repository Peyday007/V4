"""Fixed voluntary-service cohort regression; all positive values are controlled."""
import copy
from decimal import Decimal as D
import json, os
from pathlib import Path
import unittest
from goal2_captured_dossiers import historical_dossier

from test_recurring_cash import proposal, goal, audit
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

SCOPE="FIXED_VOLUNTARY_RENEWAL_COHORT_NO_PROOF_RELEASE"


def terms():
    p=proposal(capacity_per_day=6)
    p['recurring_contract']['periods'][1]['commit_day']=10
    p['recurring_contract']['periods'][2]['commit_day']=17
    p['pilot_design_contract']={
        'scope':SCOPE,'sample_size':6,'contact_schedule':[{'day':0,'contacts':3},{'day':1,'contacts':3}],
        'observation_cutoff_day':22,'review_day':23,'max_committed_expense':472,
        'minimum_paid_delivered_cleared_by_period':[{'period_id':'initial','units':4},{'period_id':'renew1','units':3},{'period_id':'renew2','units':2}],
        'late_acceptance_days':1,'late_clearance_days':1,'inter_period_review_days':1}
    return p


def g(**kw):
    return goal(target=600,cap=600,preproof_cap=472,starting_cash=472,deadline_days=24)|kw


class FixedRecurringPilot(unittest.TestCase):
    def get(self,p=None,**kw):
        a=audit(terms() if p is None else p,g(**kw))
        return a,a['conditional_recurring_pilot_audit']

    def test_fixed_counts_are_separate_and_adverse_chronology_is_bound(self):
        a,d=self.get()
        self.assertTrue(d['fits']);self.assertTrue(d['objective_path_fits'])
        self.assertEqual(D(d['all_outcome_own_cash_envelope']),472)
        t=d['scenarios']['threshold']
        self.assertEqual(t['contacts_modelled'],6)
        self.assertEqual([r['cleared_units'] for r in t['periods']],[4,3,2])
        self.assertEqual([r['clearance_day'] for r in t['periods']],[8,15,22])
        self.assertEqual(D(t['collected_cash']),900);self.assertEqual(D(t['committed_spend']),247)
        self.assertEqual(D(t['net_cash_after_pending_expense']),653)
        for row in d['scenarios'].values():
            self.assertEqual(row['contacts_modelled'],6)
            self.assertLessEqual(D(row['committed_spend']),472)
            self.assertTrue(all(D(e['available_cash_after_standing_reserve'])>=0 for e in row['events']))
            self.assertEqual(D(row['earned_but_unpaid_cash']),0)
            self.assertEqual(D(row['unpaid_committed_expense']),0)
        n=d['scenarios']['initial_only']
        self.assertEqual([r['cleared_units'] for r in n['periods']],[4,0,0])
        self.assertFalse(n['meets_fixed_thresholds'])
        self.assertEqual(D(d['scenarios']['zero_conversion']['net_cash']),-22)
        stages={s['id']:s for s in a['conditional_operating_plan']['stages']}
        self.assertEqual(stages['period_0_clear']['conditional_day'],8)
        self.assertIn('period_0_review',stages['period_1_commit']['depends_on'])
        self.assertEqual(stages['period_0_review']['conditional_review_day'],9)
        self.assertEqual(stages['proof_review']['conditional_review_day'],23)
        self.assertNotIn('initial_proof_review',stages)
        self.assertFalse(d['independently_verified']);self.assertFalse(a['execution_authorized'])

    def test_no_full_proof_release_and_no_optimistic_alternative_substitution(self):
        for kw in ({'preproof_cap':471},{'starting_cash':471},{'cap':471,'preproof_cap':471}):
            a,d=self.get(**kw);self.assertFalse(d['fits'])
            self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        a,d=self.get(target=700)
        self.assertTrue(d['fits']);self.assertFalse(d['objective_path_fits'])
        self.assertTrue(d['scenarios']['all_conversion_all_renewal']['meets_target'])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')

    def test_cutoff_inter_period_review_capacity_and_threshold_control(self):
        for key,val in [('late_clearance_days',2),('late_acceptance_days',2),('observation_cutoff_day',21),('inter_period_review_days',2)]:
            # Two-day lag would place review on the next commitment date; strict sequencing refuses.
            p=terms();p['pilot_design_contract'][key]=val
            a,d=self.get(p);self.assertFalse(d['fits'],key)
        p=terms();p['capacity_per_day']=5;self.assertFalse(self.get(p)[1]['fits'])
        p=terms();p['market_sales']=5;self.assertFalse(self.get(p)[1]['fits'])
        for mutate in (lambda x:x['minimum_paid_delivered_cleared_by_period'][1].update(units=5),
                       lambda x:x['minimum_paid_delivered_cleared_by_period'][1].update(units=0),
                       lambda x:x['minimum_paid_delivered_cleared_by_period'][1].update(period_id='initial'),
                       lambda x:x['contact_schedule'][0].update(contacts=2),
                       lambda x:x.update(scope='SCALAR_INDEPENDENT_PILOT')):
            p=terms();mutate(p['pilot_design_contract'])
            self.assertEqual(audit(p,g())['verdict'],'INVALID')

    def test_early_threshold_failure_stops_new_service_but_pays_prior_obligations(self):
        from test_standing_cash import schedule
        p=terms();p['standing_cost_contract']=schedule(('standing',24,20))
        p['pilot_design_contract']['max_committed_expense']=492
        a,d=self.get(p,preproof_cap=492,starting_cash=492)
        self.assertTrue(d['fits'])
        low=d['scenarios']['below_threshold_period_0']
        self.assertEqual([r['committed_units'] for r in low['periods']],[3,0,0])
        self.assertFalse(low['meets_fixed_thresholds'])
        self.assertEqual(D(low['standing_cost_spend']),20)
        self.assertEqual(D(low['committed_spend']),117)
        self.assertEqual(D(low['collected_cash']),300)
        self.assertTrue(any(e['action']=='PAY_STANDING_COST' and e['day']==24 for e in low['events']))
        self.assertEqual(d['scenarios']['below_threshold_period_1']['stopped_after_period_id'],'renew1')
        self.assertEqual([r['committed_units'] for r in d['scenarios']['below_threshold_period_1']['periods']],[4,2,0])
        stages={s['id']:s for s in a['conditional_operating_plan']['stages']}
        self.assertEqual(stages['period_0_review']['on_threshold_failure'],'STOP_NEW_COMMITMENTS_RECONCILE_PRIOR_LIABILITIES')
        self.assertEqual(stages['proof_review']['resolution_rule'],'REVIEW_EVEN_IF_STOPPED_OR_NO_PAYMENT; NO_SUCCESS_PREREQUISITE')

    def test_translation_recomputes_fixed_recurring_and_scope(self):
        s,_,base=fixture();p=terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(s,[p],g())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertIn('pilot_design_contract',req['local_terms'])
        shape=integration.validate_plan_review_response(req,synthetic_pass_shape(req))
        self.assertTrue(shape['valid_response']);self.assertFalse(shape['translation_verified'])
        for change in ('audit','timeline','omit','proposal','generic'):
            bad=copy.deepcopy(req);a=bad['local_plan_audit']
            if change=='audit':a['conditional_recurring_pilot_audit']['all_outcome_own_cash_envelope']='1'
            elif change=='timeline':
                next(s for s in a['conditional_operating_plan']['stages'] if s['id']=='period_1_commit')['conditional_day']=2
            elif change=='omit':a.pop('conditional_recurring_pilot_audit')
            elif change=='proposal':bad['proposed_local_inputs']['pilot_design_contract']['minimum_paid_delivered_cleared_by_period'][1]['units']=2
            else:a['conditional_recurring_audit']['no_renewal_sensitivity']['net_cash']='99999'
            bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'],change)

    def test_translation_requires_explicit_renewal_and_fixed_pilot_proof(self):
        s,_,base=fixture();p=terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(s,[p],g())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        for name in ('renewal','fixed_pilot'):
            check='translation:'+name
            self.assertIn(name,req['required_independent_checks'])
            flags=req['review_response_schema']['checks'][check]
            self.assertFalse(flags['allow_not_applicable'])
            self.assertTrue(flags['external_receipt_required_for_resolved_status'])
            response=synthetic_pass_shape(req);response['checks'].pop(check)
            self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])
            bad=copy.deepcopy(req);bad['required_independent_checks'].pop(name);repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
            bad=copy.deepcopy(req);bad['required_independent_checks'][name]='Generic approval only';repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'])
        del p['pilot_design_contract']
        req=invoke(s,[p],g())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertIn('translation:renewal',req['review_response_schema']['checks'])
        self.assertNotIn('translation:fixed_pilot',req['review_response_schema']['checks'])

    def test_peak_funding_includes_entire_cohort_and_existing_recent_hold(self):
        from test_objective_funding import funded, scoped
        from test_peak_funding_windows import windowed
        s,_,_=fixture()
        obj=funded(g(),prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0)
        for cap,expected in [(477,False),(478,True)]:
            a=invoke(s,[scoped(terms())],windowed(obj,total=700,before=700,weekly=cap))['proposals'][0]
            d=a['conditional_recurring_pilot_audit']
            check=d['peak_funding_checks']['rolling_seven_day_new_peak_ceiling']
            self.assertEqual(D(check['required']),478)
            self.assertEqual(d['fits'],expected)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_real_periodic_open_dossier_cannot_fill_price_or_renewal(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        docs=json.loads(path.read_text())['investigations']['dossiers']
        d=historical_dossier(docs,'emergency_generator_monthly_test')
        price=next(i for i in d['model']['inputs'] if i['name']=='rev')
        self.assertEqual(d['verdict'],'OPEN');self.assertIsNone(price['low'])
        self.assertFalse(d['model']['support']['demand']['established'])
        p=terms();p['price']=price['low']
        out=invoke(path,[p],g())
        self.assertEqual(out['proposals'][0]['verdict'],'MISSING_INPUTS')
        self.assertNotIn('conditional_recurring_pilot_audit',out['proposals'][0])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])
