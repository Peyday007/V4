"""Controlled fixed-pilot owner-time boundary. No actual labor or fee proof."""
import copy, os, unittest
from pathlib import Path
from test_payer_fixed_pilot import p,g,audit,fixed,ADVANCE,DIRECT,BORNE
from test_payer_receipt_binding import case, held
from test_plan_integration import invoke
SCOPE="ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_CONTACT_BOOK_ACCEPT_FEE_VENDOR_RECONCILE"
G_SCOPE="REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY"

def labor(route=ADVANCE):
    return dict(scope=SCOPE,fixed_minutes_by_day=[{'day':0,'minutes':3}],minutes_per_contact=1,
        minutes_per_booking=2,minutes_per_acceptance=3,minutes_per_clearance=4,
        minutes_per_vendor_booking=5,minutes_per_principal_clearance=6 if route==ADVANCE else 0,
        minutes_per_missed_principal=8 if route==ADVANCE else 0)

def objective(**kw):
    budget=dict(scope=G_SCOPE,total_remaining_minutes=1000,available_minutes_by_day=[200]*21)
    budget.update(kw)
    return g(owner_time_budget=budget)
def proposal(route=ADVANCE,**kw):
    q=p(route,owner_labor_contract=labor(route));q.update(kw);return q

class PayerOwnerTime(unittest.TestCase):
    def test_all_contact_daily_obligations_and_distinct_principal(self):
        a=fixed(proposal(),objective());o=a['owner_time']
        self.assertTrue(a['fits'],a['failures'])
        self.assertEqual(o['total_minutes'],233) # 3 + 10*(1+2+3+4+5+max(6,8))
        self.assertEqual(o['daily_upper_minutes'][0],43)
        self.assertEqual(o['daily_upper_minutes'][5],60) # fee late window + missed principal on due date
        self.assertEqual(o['daily_upper_minutes'][6],40)
        self.assertTrue(a['joined_threshold_path']['owner_time']['fits'])
        self.assertFalse(a['stop_go']['execution_authorized'])
    def test_hard_daily_total_week_and_cutoff(self):
        daily=[200]*21;daily[5]=59
        for kwargs in (dict(available_minutes_by_day=daily),dict(total_remaining_minutes=232),
                       dict(weekly_windows=[{'start_day':0,'end_day':6,'remaining_minutes':232},
                         {'start_day':7,'end_day':13,'remaining_minutes':1000},{'start_day':14,'end_day':20,'remaining_minutes':1000}])):
            with self.subTest(kwargs=kwargs):
                a=fixed(proposal(),objective(**kwargs))
                self.assertFalse(a['fits']);self.assertIn('PILOT_OWNER_TIME_ENVELOPE',a['failures'])
                self.assertIsNone(a['joined_threshold_path'])
    def test_route_specific_labor_and_no_silent_omission(self):
        self.assertEqual(fixed(proposal(DIRECT),objective())['owner_time']['total_minutes'],153)
        self.assertEqual(fixed(proposal(BORNE),objective())['owner_time']['total_minutes'],153)
        for q in (proposal(owner_labor_contract={}),proposal(owner_labor_contract={k:v for k,v in labor().items() if k!='minutes_per_missed_principal'}),
                  proposal(DIRECT,owner_labor_contract=labor(ADVANCE)),p()):
            self.assertEqual(audit(q,objective())['verdict'],'INVALID')
        self.assertEqual(audit(proposal(),g())['verdict'],'INVALID')
        q=proposal();q.pop('pilot_design_contract')
        self.assertEqual(audit(q,objective())['verdict'],'INVALID')
    def test_joined_scale_time_bound_and_stale_local_contract(self):
        a=fixed(proposal(),objective(total_remaining_minutes=233))
        self.assertFalse(a['fits']);self.assertIn('JOINED_OWNER_TIME_LIMITED_SCALE',a['failures'])
        s,q,o=case();q['owner_labor_contract']=labor();o.update(owner_time_budget=objective()['owner_time_budget'])
        h=held(s,q,o);q=copy.deepcopy(q);q['owner_labor_contract']['minutes_per_missed_principal']=9
        h2=held(s,q,o)
        self.assertNotEqual(h['fingerprint'],h2['fingerprint'])
        self.assertFalse(h['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unqualified_ledger(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[proposal()],objective())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
