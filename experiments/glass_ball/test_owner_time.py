"""Owner labor capacity, controlled diagnostic fixtures, no actual labor receipts."""
import os, unittest
from pathlib import Path
from test_scalar_delivery import proposal, goal
from test_plan_integration import fixture, invoke
from test_structural import GOAL, OLD

G_SCOPE="REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY"
P_SCOPE="ALL_OWNER_WORK_FIXED_DATED_PLUS_DISJOINT_PER_CONTACT_BOOK_ACCEPT_CLEAR"
def g(**changes):
    return goal(owner_time_budget=dict(scope=G_SCOPE,total_remaining_minutes=100,
                available_minutes_by_day=[60,0,30,0,30])) | changes
def p(**changes):
    return proposal(owner_labor_contract=dict(scope=P_SCOPE,fixed_minutes_by_day=[
        {'day':0,'minutes':20},{'day':4,'minutes':10}],
        minutes_per_contact=10,minutes_per_booking=10,minutes_per_acceptance=15,
        minutes_per_clearance=5)) | changes
def audit(p0,g0):
    return invoke(fixture()[0],[p0],g0)['proposals'][0]

class OwnerTime(unittest.TestCase):
    def test_exact_independent_time_check_with_cumulative_and_daily_cap(self):
        a=audit(p(),g())
        b=a['conditional_owner_time_audit']['base']
        self.assertTrue(b['fits']);self.assertEqual(b['total_minutes'],70)
        self.assertEqual(b['minutes_by_day'],[40,0,15,0,15])
        self.assertFalse(a['execution_authorized'])
        for key, value in [('total_remaining_minutes',69),('available_minutes_by_day',[39,0,30,0,30])]:
            gg=g();gg['owner_time_budget'][key]=value
            blocked=audit(p(),gg)
            self.assertTrue(blocked['conditional_cash']['meets_target'])
            self.assertFalse(blocked['conditional_owner_time_audit']['base']['fits'])
            self.assertEqual(blocked['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
            self.assertEqual(blocked['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
    def test_failed_contacts_count_and_late_payment_leaves_labor_obligation(self):
        pp=p(contacts_per_day=5,reply_rate=0)
        b=audit(pp,g())['conditional_owner_time_audit']['base']
        self.assertEqual(b['minutes_by_day'][0],70);self.assertFalse(b['fits'])
        late=audit(p(),g())['conditional_owner_time_audit']['late_clearance_no_release']
        self.assertEqual(late['outstanding_clearance_minutes'],5)
        self.assertFalse(late['fits'])
    def test_incomplete_unknown_and_unsupported_contracts_fail_closed(self):
        for gg in [g(owner_time_budget=None),g(owner_time_budget=dict(scope=G_SCOPE,total_remaining_minutes=20,available_minutes_by_day=[5]))]:
            r=invoke(fixture()[0],[p()],gg)
            self.assertEqual(r['verdict'],'INVALID_OWNER_TIME_BUDGET');self.assertFalse(r['proposals'])
        bad=[proposal(),p(owner_labor_contract={'scope':P_SCOPE}),p(batch_contract={}),p(recurring_contract={})]
        q=p();q.pop('acquisition_cost_scope');q.pop('acquisition_cost_per_contact');bad.append(q)
        for pp in bad:
            a=audit(pp,g());self.assertEqual(a['verdict'],'INVALID');self.assertNotIn('conditional_cash',a)
        a=audit(p(),goal());self.assertEqual(a['verdict'],'INVALID')
    def test_real_historical_proposal_cannot_assume_owner_time_or_qualify(self):
        gg=dict(GOAL, owner_time_budget={'scope':G_SCOPE,'total_remaining_minutes':60,'available_minutes_by_day':[60]*(GOAL['deadline_days']+1)})
        a=audit(OLD,gg)
        self.assertEqual(a['verdict'],'INVALID');self.assertNotIn('conditional_cash',a)
    def test_fit_review_fingerprint_and_legacy_boundary(self):
        from planning import map_mechanisms
        state,_,bound=fixture()
        src=p()
        bound.update({k:v for k,v in src.items() if k not in ('mechanism','buyer','offer','acquisition','fulfillment','price','cost_per_sale','fee_rate')})
        bound.update(reply_rate=.5,close_rate=.5,contacts_per_day=4)
        gg=g(target=200,cap=2000,starting_cash=2000,preproof_cap=2000)
        gg['owner_time_budget'].update(total_remaining_minutes=1000,available_minutes_by_day=[300]*5)
        a=invoke(state,[bound],gg)['proposals'][0]
        req=a['gb2_binding']['objective_fit_review_request']
        self.assertEqual(req['supplied_terms']['owner_labor_contract'],src['owner_labor_contract'])
        self.assertIn('owner_time',req['required_proofs'])
        self.assertFalse(req['execution_authorized'])
        gg['owner_time_budget']['total_remaining_minutes']=1
        a=invoke(state,[bound],gg)['proposals'][0]
        self.assertNotIn('objective_fit_review_request',a['gb2_binding'])
        self.assertEqual(a['verdict'],'STRUCTURAL_CORRECTION_REQUIRED')
        self.assertEqual(map_mechanisms(gg,[bound],{},lambda *_:False)['verdict'],'OWNER_TIME_REQUIRES_STRUCTURAL_AUDIT')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact real ledger required')
    def test_current_real_ledger_not_promoted_by_explicit_time(self):
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p()],g())
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
        self.assertFalse(r['execution_authorized'])
