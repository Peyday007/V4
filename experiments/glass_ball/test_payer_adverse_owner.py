"""Controlled mixed adverse owner workload on the exact payer fixed-cohort path."""
import copy,os,unittest
from pathlib import Path
from test_payer_adverse import q,o,adverse,fixed,audit,ADVANCE,DIRECT,BORNE
from test_payer_owner_time import labor,objective
from test_payer_receipt_binding import case,held
from test_plan_integration import invoke

SCOPE="ALL_PAYER_OWNER_WORK_FIXED_DATED_AND_DISJOINT_ACCEPT_OR_REJECT_FEE_REFUND_VENDOR_RECONCILE"

def mixed_labor(route=ADVANCE,**kw):
    return dict(labor(route),scope=SCOPE,minutes_per_rejection_assessment=7,
                minutes_per_rejection_resolution=11,minutes_per_fee_refund=13)|kw

def mixed(route=ADVANCE,**kw):
    return q(route,owner_labor_contract=mixed_labor(route))|kw

def obj(**kw):
    return o(owner_time_budget=objective(**kw)["owner_time_budget"])

class PayerAdverseOwner(unittest.TestCase):
    def test_mutually_exclusive_total_daily_and_weekly(self):
        a=fixed(mixed(),obj(weekly_windows=[{'start_day':0,'end_day':6,'remaining_minutes':1000},
                        {'start_day':7,'end_day':13,'remaining_minutes':1000},
                        {'start_day':14,'end_day':20,'remaining_minutes':1000}]))
        w=a['owner_time'];self.assertTrue(a['fits'],a['failures'])
        # common per unit 1+2+5+max(6,8)=16; accepted+fee+refund 3+4+13=20;
        # rejection assessment/resolution 7+11=18. Never sum both paths.
        self.assertEqual(w['total_minutes'],363)
        self.assertEqual(w['weekly_upper_minutes'][0]['upper_minutes'],363)
        self.assertEqual(w['daily_upper_minutes'][0],43)
        self.assertEqual(w['daily_upper_minutes'][2],175) # mixed overlapping cohorts, distinct branch maxima
        self.assertEqual(w['daily_upper_minutes'][5],190)
        self.assertEqual(w['daily_upper_minutes'][6],105)
        self.assertEqual(w['per_unit_branch_minutes'],{'accepted_retained_fee':23,'rejected':34,'accepted_fee_refunded':36})
        self.assertEqual(a['joined_threshold_path']['owner_time']['total_minutes'],723)
        self.assertFalse(a['stop_go']['execution_authorized'])

    def test_independent_event_timing_enumeration_including_week_boundary(self):
        # Independent exhaustive per-unit event timing, not a call to the
        # production branch/window generator. Both adverse endpoints may
        # coexist across distinct contacts, never on the same engagement.
        windows=[{'start_day':0,'end_day':4,'remaining_minutes':1000},
                 {'start_day':5,'end_day':11,'remaining_minutes':1000},
                 {'start_day':12,'end_day':18,'remaining_minutes':1000},
                 {'start_day':19,'end_day':20,'remaining_minutes':1000}]
        b=obj(weekly_windows=windows)
        a=fixed(mixed(),b);w=a['owner_time']
        outcomes=[]
        for principal in (6,8):
            for rejection_day in (1,2):
                outcomes.append([(0,8),(1,7),(rejection_day,11),(5,principal)])
            for clearance in (2,3,4):
                outcomes.append([(0,8),(1,3),(clearance,4),(5,principal)])
                for refund_day in (clearance,clearance+1):
                    outcomes.append([(0,8),(1,3),(clearance,4),(refund_day,13),(5,principal)])
        self.assertEqual(max(sum(m for _,m in x) for x in outcomes),36)
        def upper(start,end):
            return (3 if start<=0<=end else 0)+sum(5*max(sum(m for d,m in x if start<=d+offset<=end)
                for x in outcomes) for offset in (0,1))
        self.assertEqual(w['daily_upper_minutes'],[upper(d,d) for d in range(21)])
        self.assertEqual([r['upper_minutes'] for r in w['weekly_upper_minutes']],
                         [upper(r['start_day'],r['end_day']) for r in windows])

    def test_each_constraint_fails_closed_without_reusing_work(self):
        daily=[200]*21;daily[5]=189
        for kw in (dict(total_remaining_minutes=362),dict(available_minutes_by_day=daily),
            dict(weekly_windows=[{'start_day':0,'end_day':6,'remaining_minutes':362},
                  {'start_day':7,'end_day':13,'remaining_minutes':1000},{'start_day':14,'end_day':20,'remaining_minutes':1000}])):
            with self.subTest(kw=kw):
                a=fixed(mixed(),obj(**kw));self.assertFalse(a['fits'])
                self.assertIn('PILOT_OWNER_TIME_ENVELOPE',a['failures']);self.assertIsNone(a['joined_threshold_path'])
        a=fixed(mixed(),obj(total_remaining_minutes=363))
        self.assertFalse(a['fits']);self.assertIn('JOINED_OWNER_TIME_LIMITED_SCALE',a['failures'])
        self.assertFalse(a['joined_threshold_path']['execution_authorized'])

    def test_route_and_longer_remedy_or_refund(self):
        self.assertEqual(fixed(mixed(DIRECT),obj())['owner_time']['total_minutes'],283)
        self.assertEqual(fixed(mixed(BORNE),obj())['owner_time']['total_minutes'],283)
        a=fixed(mixed(payer_adverse_contract=adverse(refund_due_days_after_late_fee_clearance=2)),obj())
        self.assertTrue(a['fits'],a['failures'])
        self.assertIn(7,a['owner_time']['possible_adverse_owner_work_days'])
        self.assertTrue(all(not r['if_adverse_observed']['new_commitments_authorized'] for r in a['joined_threshold_path']['scale_contact_schedule']))
        a=fixed(mixed(payer_adverse_contract=adverse(rejection_resolution_days_after_acceptance_due=22)),obj())
        self.assertFalse(a['fits']);self.assertTrue(a['owner_time']['work_outside_objective_window'])

    def test_strict_contract_and_scope_change(self):
        for ll in (labor(),mixed_labor(minutes_per_fee_refund=None),mixed_labor(minutes_per_rejection_assessment=-1),
                   mixed_labor(minutes_per_rejection_resolution=True),{k:v for k,v in mixed_labor().items() if k!='minutes_per_fee_refund'},
                   mixed_labor(unknown_work=20)):
            self.assertEqual(audit(q(owner_labor_contract=ll),obj())['verdict'],'INVALID')
        pp=mixed();pp.pop('payer_adverse_contract');self.assertEqual(audit(pp,obj())['verdict'],'INVALID')
        self.assertEqual(audit(mixed(),o())['verdict'],'INVALID')
        self.assertEqual(audit(mixed(DIRECT,owner_labor_contract=mixed_labor()),obj())['verdict'],'INVALID')
        s,r,g=case();r.update(payer_adverse_contract=adverse(),pilot_design_contract=q()['pilot_design_contract'],owner_labor_contract=mixed_labor())
        g.update(preproof_cap='332.50',owner_time_budget=obj()['owner_time_budget'])
        a=held(s,r,g);r=copy.deepcopy(r);r['owner_labor_contract']['minutes_per_fee_refund']=14
        b=held(s,r,g)
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
        self.assertFalse(a['execution_authorized']);self.assertFalse(b['execution_authorized'])
        self.assertIn('owner_work',a['evidence_requirements'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_ledger_never_promoted(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[mixed()],obj())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
if __name__=='__main__':unittest.main()
