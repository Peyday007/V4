"""Controlled false-hold replay: allocate on remaining owner work before cash commitment."""
import os,unittest
from decimal import Decimal as D
from pathlib import Path
from test_payer_adverse_owner import mixed,obj,mixed_labor
from test_payer_adverse import fixed,adverse
from test_payer_owner_time import proposal,objective
from test_plan_integration import invoke

class JoinedOwnerAllocation(unittest.TestCase):
    def test_shift_past_zero_owner_day_without_losing_target(self):
        daily=[200]*21;daily[8]=0
        p=mixed();g=obj(available_minutes_by_day=daily)
        a=fixed(p,g);self.assertTrue(a['fits'],a['failures'])
        j=a['joined_threshold_path'];self.assertEqual([r['contact_day'] for r in j['scale_contact_schedule']],[9,10])
        self.assertEqual(D(j['target_metric']),D('163'))
        self.assertTrue(j['owner_time']['fits'])
        self.assertEqual(j['owner_time']['daily_upper_minutes'][8],0)
        self.assertEqual(j['owner_capacity_allocation']['limited_days'][0]['allocated_contacts'],0)
        self.assertEqual(j['owner_capacity_allocation']['limited_days'][0]['day'],8)
        self.assertTrue(all(D(r['full_incremental_cost_reserved'])==D('33.25')*r['contacts'] and not r['if_adverse_observed']['new_commitments_authorized'] for r in j['scale_contact_schedule']))
        self.assertFalse(j['execution_authorized'])

    def test_weekly_headroom_and_partial_daily_count(self):
        w=[{'start_day':0,'end_day':6,'remaining_minutes':1000},
           {'start_day':7,'end_day':13,'remaining_minutes':0},
           {'start_day':14,'end_day':20,'remaining_minutes':1000}]
        a=fixed(mixed(),obj(weekly_windows=w));self.assertTrue(a['fits'],a['failures'])
        j=a['joined_threshold_path'];self.assertEqual([r['contact_day'] for r in j['scale_contact_schedule']],[14,15])
        self.assertEqual(j['owner_time']['weekly_upper_minutes'][1]['upper_minutes'],0)
        daily=[200]*21;daily[8]=24
        a=fixed(mixed(),obj(available_minutes_by_day=daily));self.assertTrue(a['fits'],a['failures'])
        j=a['joined_threshold_path'];self.assertEqual(j['scale_contact_schedule'][0]['contacts'],3)
        self.assertEqual(j['owner_time']['daily_upper_minutes'][8],24)
        self.assertTrue(j['owner_time']['fits'])

    def test_total_cap_holds_before_commitment_not_after(self):
        a=fixed(mixed(),obj(total_remaining_minutes=363));j=a['joined_threshold_path']
        self.assertFalse(a['fits']);self.assertIn('JOINED_OWNER_TIME_LIMITED_SCALE',a['failures'])
        self.assertEqual(j['scale_contacts'],0);self.assertEqual(j['scale_contact_schedule'],[])
        self.assertTrue(j['owner_time']['fits']);self.assertEqual(j['owner_time']['total_minutes'],363)
        self.assertEqual(j['target_metric'],'134.00')
        self.assertFalse(j['proof_released'])
        a=fixed(mixed(),obj(total_remaining_minutes=399));j=a['joined_threshold_path']
        self.assertLessEqual(j['owner_time']['total_minutes'],399)
        self.assertEqual(j['scale_contacts'],1);self.assertFalse(a['fits'])

    def test_ordinary_payer_policy_same_remaining_owner_logic(self):
        daily=[200]*21;daily[10]=0 # review at day9, ordinary path starts day10
        a=fixed(proposal(),objective(available_minutes_by_day=daily))
        self.assertTrue(a['fits'],a['failures'])
        self.assertTrue(a['joined_threshold_path']['owner_time']['fits'])
        self.assertTrue(all(r['contact_day']>10 for r in a['joined_threshold_path']['scale_contact_schedule']))

    def test_principal_max_label_when_clearance_larger(self):
        a=fixed(mixed(owner_labor_contract=mixed_labor(minutes_per_principal_clearance=12)),obj())
        branch=a['owner_time']['per_unit_event_windows']['accepted_fee_refunded']
        r=next(r for r in branch if 'principal' in r['term'])
        self.assertEqual(r['term'],'max_minutes_per_principal_clearance_or_missed_principal')
        self.assertEqual(r['minutes'],12)
        self.assertEqual(a['owner_time']['total_minutes'],403)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_ledger_no_admission(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[mixed()],obj())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])

if __name__=='__main__':unittest.main()
