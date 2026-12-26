"""Controlled exact terminal contact count: minimize tested cohort without changing proof threshold."""
import os,unittest
from fractions import Fraction
from decimal import Decimal as D
from pathlib import Path
from test_payer_adverse_owner import mixed,obj
from test_payer_adverse import o,fixed
from test_plan_integration import invoke
import planning

class JoinedTerminalCohort(unittest.TestCase):
    def test_discrete_net_target_false_hold_at_deadline(self):
        daily=[200]*15;daily[8]=24
        budget=dict(obj()['owner_time_budget'],available_minutes_by_day=daily)
        a=fixed(mixed(),o(target=163,deadline_days=14,owner_time_budget=budget))
        self.assertTrue(a['fits'],a['failures'])
        j=a['joined_threshold_path'];self.assertEqual(D(j['target_metric']),163)
        self.assertEqual([(r['contact_day'],r['contacts']) for r in j['scale_contact_schedule']],[(8,3),(9,4)])
        self.assertEqual(j['scale_contacts'],7)
        self.assertEqual(j['owner_time']['total_minutes'],615)
        self.assertTrue(j['owner_time']['fits'])
        self.assertEqual(D(j['scale_contact_schedule'][-1]['full_incremental_cost_reserved']),133)
        self.assertFalse(j['execution_authorized'])
    def test_same_minimum_for_collected_cash_and_net_cash(self):
        a=fixed(mixed(),o(target=185,target_kind='collected_cash',owner_time_budget=obj()['owner_time_budget']))
        j=a['joined_threshold_path'];self.assertTrue(j['fits'],j['failures'])
        self.assertEqual(j['scale_contacts'],7);self.assertEqual(D(j['target_metric']),200)
        self.assertFalse(j['proof_released'])
        a=fixed(mixed(),obj())
        j=a['joined_threshold_path'];self.assertEqual(j['scale_contacts'],7);self.assertEqual(D(j['target_metric']),163)
    def test_exhaustive_small_domain_against_exact_literal_search(self):
        # Nonmonotone discrete success gains, all starting fractional phases,
        # costs at/around both monotonic boundaries and no-target cases.
        for rate in (Fraction(1,10),Fraction(3,10),Fraction(2,3),Fraction(5,7),Fraction(9,10)):
            for before in range(10):
                for cap in (1,3,8,20):
                    for gain,cost in ((5,0),(10,1),(1,1),(3,1),(4,2),(7,2)):
                        for gap in (1,3,7,21):
                            prev=(rate*before).__floor__()
                            want=next((n for n in range(1,cap+1) if gain*((rate*(before+n)).__floor__()-prev)-n*cost>=gap),None)
                            r=planning.terminal_contact_count(before,cap,rate,D(gap),D(gain),D(cost))
                            with self.subTest(rate=rate,before=before,cap=cap,gain=gain,cost=cost,gap=gap):
                                self.assertEqual(r['minimum_target_contacts'],want)
                                self.assertNotEqual(r['status'],'BOUNDED_SEARCH_INCOMPLETE')
    def test_huge_exact_monotonic_and_bounded_ambiguous(self):
        r=planning.terminal_contact_count(0,10**12,Fraction(3,10),D('30000000000'),D(18),D(1))
        n=r['minimum_target_contacts'];self.assertIsNotNone(n)
        self.assertGreaterEqual(18*((3*n)//10)-n,30000000000)
        self.assertLess(18*((3*(n-1))//10)-(n-1),30000000000)
        # Very weak positive long-run contribution, fractional phase. If
        # bounded exact scan cannot resolve minimum, never claim it.
        r=planning.terminal_contact_count(0,10**12,Fraction(499999,1000000),D('0.000001'),D('2.00000400001'),D(1))
        if r['status']=='BOUNDED_SEARCH_INCOMPLETE':self.assertIsNone(r['minimum_target_contacts'])
        else:
            n=r['minimum_target_contacts']
            if n is not None:self.assertGreaterEqual(Fraction('2.00000400001')*((499999*n)//1000000)-n,Fraction('0.000001'))
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_real_ledger_no_admission(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[mixed()],obj())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
if __name__=='__main__':unittest.main()
