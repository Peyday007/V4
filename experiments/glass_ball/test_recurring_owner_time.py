"""Finite renewal capacity: controlled schedules, not observed work or sales."""
import copy, json, os, unittest
from pathlib import Path
from goal2_captured_dossiers import historical_dossier
from test_fixed_recurring_pilot import terms, g
from test_recurring_cash import audit
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

SCOPE="ALL_RECURRING_OWNER_WORK_DATED_FIXED_AND_DISJOINT_CONTACT_COMMIT_ACCEPT_CLEAR_REVIEW"
BUDGET="REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY"

def labor():
    return dict(scope=SCOPE,fixed_minutes_by_day=[{'day':0,'minutes':20},{'day':24,'minutes':10}],
        minutes_per_contact=10,minutes_per_booking=10,minutes_per_acceptance=15,minutes_per_clearance=5,
        minutes_per_renewal_eligibility_check=2,
        inter_period_review_minutes=[{'period_id':'initial','minutes':10},{'period_id':'renew1','minutes':10}],
        final_review_minutes=15)
def p():
    return terms()|{'owner_labor_contract':labor()}
def goal(**kw):
    return g(owner_time_budget=dict(scope=BUDGET,total_remaining_minutes=800,available_minutes_by_day=[100]*25))|kw

class RecurringOwnerTime(unittest.TestCase):
    def test_all_outcome_owner_work_and_actual_dates(self):
        a=audit(p(),goal());d=a['conditional_recurring_pilot_audit'];t=d['owner_time']
        self.assertTrue(d['fits']);self.assertTrue(t['fits'])
        self.assertEqual(t['scenarios']['threshold']['total_minutes'],409)
        # 30 fixed + 60 contacts + 18*30 service work + 35 review + 12*2 renewal checks.
        self.assertEqual(t['scenarios']['all_conversion_all_renewal']['total_minutes'],689)
        daily=t['scenarios']['all_conversion_all_renewal']['minutes_by_day']
        self.assertEqual([daily[i] for i in [0,1,3,5,8,9,10,12,15,16,17,19,22,23,24]],
                         [50,30,60,90,30,22,60,90,30,22,60,90,30,15,10])
        stopped=t['scenarios']['below_threshold_period_0']
        # Never erase attempted work, final reconciliation, or reserved review time.
        self.assertEqual(stopped['total_minutes'],221)
        self.assertEqual(stopped['minutes_by_day'][9],16)
        self.assertEqual(stopped['minutes_by_day'][23],15)
        self.assertFalse(a['execution_authorized'])
    def test_threshold_only_capacity_is_not_all_outcome_capacity(self):
        for key,value in [('total_remaining_minutes',688),('available_minutes_by_day',[89 if i==5 else 100 for i in range(25)])]:
            gg=goal();gg['owner_time_budget'][key]=value
            a=audit(p(),gg);d=a['conditional_recurring_pilot_audit']
            self.assertTrue(d['cash_design_fits']);self.assertTrue(d['scenarios']['threshold']['meets_target'])
            self.assertTrue(d['owner_time']['scenarios']['threshold']['fits'])
            self.assertFalse(d['owner_time']['scenarios']['all_conversion_all_renewal']['fits'])
            self.assertFalse(d['fits']);self.assertFalse(d['objective_path_fits'])
            self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        gg=goal()
        gg['owner_time_budget']['weekly_windows']=[{'start_day':0,'end_day':6,'remaining_minutes':229},
            {'start_day':7,'end_day':13,'remaining_minutes':700},{'start_day':14,'end_day':20,'remaining_minutes':700},
            {'start_day':21,'end_day':24,'remaining_minutes':400}]
        d=audit(p(),gg)['conditional_recurring_pilot_audit']
        self.assertEqual(d['owner_time']['scenarios']['all_conversion_all_renewal']['weekly_limit_exceeded'],[0])
        self.assertFalse(d['fits'])
    def test_incomplete_wrong_scope_missing_review_or_generic_refuses(self):
        cases=[]
        z=p();z.pop('pilot_design_contract');cases.append(z)
        z=p();z['owner_labor_contract']['inter_period_review_minutes'][1]['period_id']='initial';cases.append(z)
        z=p();z['owner_labor_contract'].pop('minutes_per_renewal_eligibility_check');cases.append(z)
        z=p();z['owner_labor_contract']['final_review_minutes']=-1;cases.append(z)
        z=p();z['owner_labor_contract']['scope']='ALL_OWNER_WORK_FIXED_DATED_PLUS_DISJOINT_PER_CONTACT_BOOK_ACCEPT_CLEAR';cases.append(z)
        for z in cases:
            self.assertEqual(audit(z,goal())['verdict'],'INVALID')
        self.assertEqual(audit(terms(),goal())['verdict'],'INVALID')
        self.assertEqual(audit(p(),g())['verdict'],'INVALID')
    def test_review_binds_time_budget_labor_results_and_mandatory_proof(self):
        state,_,base=fixture();z=p()
        z.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[z],goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertEqual(req['local_terms']['owner_labor_contract']['proposed_value'],labor())
        self.assertIn('translation:owner_time',req['review_response_schema']['checks'])
        shape=synthetic_pass_shape(req)
        self.assertTrue(integration.validate_plan_review_response(req,shape)['valid_response'])
        self.assertFalse(integration.validate_plan_review_response(req,shape)['translation_verified'])
        for change in ('audit','budget','labor','omit_check','timeline'):
            bad=copy.deepcopy(req);a=bad['local_plan_audit']
            if change=='audit':a['conditional_recurring_pilot_audit']['owner_time']['scenarios']['threshold']['total_minutes']=0
            elif change=='budget':bad['objective']['owner_time_budget']['total_remaining_minutes']=1
            elif change=='labor':bad['proposed_local_inputs']['owner_labor_contract']['final_review_minutes']=0
            elif change=='omit_check':bad['required_independent_checks'].pop('owner_time')
            else: next(s for s in a['conditional_operating_plan']['stages'] if s['id']=='period_0_review')['conditional_review_day']=4
            bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'],change)
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unpriced_renewal_cannot_become_time_feasible(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=historical_dossier(json.loads(path.read_text())['investigations']['dossiers'],'emergency_generator_monthly_test')
        source=next(r for r in d['model']['inputs'] if r['name']=='rev');self.assertIsNone(source['low'])
        z=p();z['price']=source['low']
        out=invoke(path,[z],goal());self.assertEqual(out['proposals'][0]['verdict'],'MISSING_INPUTS')
        self.assertIsNone(out['gb2_integration']['selected_plan']);self.assertFalse(out['execution_authorized'])
