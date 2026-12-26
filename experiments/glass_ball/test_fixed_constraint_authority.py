"""Controlled exact fixed path funding/labor vs deliberately different generic path."""
import copy, unittest
from decimal import Decimal as D
from test_fixed_pilot_design import p,g,get
from test_peak_funding_windows import windowed
from test_objective_funding import funded,run
from test_owner_time import G_SCOPE,P_SCOPE
import plan_integration as pi

def peak_case(**kw):
    raw=p(price=200,cost_per_sale=1,fee_rate=0,acquisition_cost_per_contact=5,
          reply_rate=.1,close_rate=.5,contacts_per_day=20,capacity_per_day=10,market_sales=500)
    gg=windowed(funded(g(target=400,deadline_days=30,cap=20000,starting_cash=10000),
        prior_goal_spent=0,prior_goal_held_unpaid=0,other_unavailable_cash_excluding_goal_held_unpaid=0),
        total=20000,before=270,weekly=20000)
    gg['peak_funding_contract'].update(kw)
    return raw,gg
def time_case(*,daily=50,total=250):
    raw=p(reply_rate=.1,close_rate=.5,contacts_per_day=20,capacity_per_day=10,market_sales=500,
          owner_labor_contract={'scope':P_SCOPE,'fixed_minutes_by_day':[],
            'minutes_per_contact':5,'minutes_per_booking':1,'minutes_per_acceptance':1,'minutes_per_clearance':1})
    gg=g(target=400,deadline_days=30,owner_time_budget={'scope':G_SCOPE,'total_remaining_minutes':total,
          'available_minutes_by_day':[daily]*31})
    return raw,gg
def joined(a):
    return a['conditional_execution_sequence']['proof_gate']['validation_experiment']['fixed_design_audit']

class FixedConstraintAuthority(unittest.TestCase):
    def test_generic_peak_failure_does_not_override_exact_fixed_reserve(self):
        raw,gg=peak_case()
        a=run(raw,gg)['proposals'][0];d=joined(a);j=d['joined_threshold_path']
        self.assertTrue(d['fits']);self.assertTrue(j['peak_funding_check']['fits'])
        self.assertFalse(a['conditional_peak_funding_audit']['base']['fits'])
        self.assertEqual(D(a['conditional_peak_funding_audit']['base']['new_plan_peak_funding']),261)
        self.assertEqual(D(j['peak_full_reservation_exposure']),60)
        self.assertEqual(D(j['net_cash']),1542)
        self.assertEqual(a['verdict'],'CONDITIONAL_ARITHMETIC_PASS')
        self.assertIn('PEAK_FUNDING_EXCEEDS_CEILING',[x['code'] for x in a['generic_comparator_flags']])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_FEASIBLE_PENDING_EVIDENCE')
        self.assertTrue(pi.fit_admission_prerequisites(gg,a)['declared_inputs_complete'])
        self.assertFalse(pi.fit_admission_prerequisites(gg,a)['can_admit'])
        tamper=copy.deepcopy(a);joined(tamper)['joined_threshold_path']['peak_funding_check']['fits']=False
        self.assertIn('MATCHED_PEAK_FUNDING_PATH',pi.fit_admission_prerequisites(gg,tamper)['missing_declared_inputs'])
        self.assertFalse(a['execution_authorized'])
    def test_fixed_exact_peak_still_blocks_and_nonpositive_contribution_remains(self):
        raw,gg=peak_case(before_proof_peak_funding_ceiling=69)
        a=run(raw,gg)['proposals'][0]
        self.assertFalse(joined(a)['fits']);self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertIn('MATCHED_PEAK_FUNDING_PATH',pi.fit_admission_prerequisites(gg,a)['missing_declared_inputs'])
        raw,gg=peak_case()
        raw['reply_rate']=.01
        a=run(raw,gg)['proposals'][0]
        self.assertIn('NONPOSITIVE_ACQUISITION_ADJUSTED_CONTRIBUTION',[f['code'] for f in a['flags']])
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertFalse(a['execution_authorized'])
    def test_generic_owner_time_uses_different_contact_policy(self):
        raw,gg=time_case()
        a,v=get(raw,gg);d=joined(a);j=d['joined_threshold_path']
        self.assertTrue(d['fits']);self.assertFalse(a['conditional_owner_time_audit']['base']['fits'])
        self.assertEqual(a['conditional_owner_time_audit']['base']['total_minutes'],1339)
        self.assertEqual(j['owner_time']['total_minutes'],80)
        self.assertTrue(j['owner_time']['fits'])
        self.assertEqual(a['verdict'],'CONDITIONAL_ARITHMETIC_PASS')
        self.assertIn('OWNER_TIME_SCHEDULE_EXCEEDS_BUDGET_OR_LEAVES_WORK',[x['code'] for x in a['generic_comparator_flags']])
        self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_FEASIBLE_PENDING_EVIDENCE')
        for params in ({'daily':29},{'total':79}):
            raw,gg=time_case(**params)
            a,_=get(raw,gg);self.assertFalse(joined(a)['fits'])
            self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
            self.assertFalse(a['execution_authorized'])

if __name__=='__main__':unittest.main()
