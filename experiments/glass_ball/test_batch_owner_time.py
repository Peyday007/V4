"""Controlled joint-cohort workload, with immutable actual unpriced negative."""
import copy, json, os, unittest
from pathlib import Path
import test_fixed_batch_pilot as batch_fixture
from test_plan_integration import fixture, invoke
from test_plan_review_response import synthetic_pass_shape
from test_whole_plan_review_integrity import repack
import plan_integration as integration

SCOPE="ALL_FIXED_JOINT_BATCH_OWNER_WORK_DATED_AND_DISJOINT_SHARED_AND_PER_UNIT"
BUDGET="REMAINING_OWNER_MINUTES_FOR_THIS_NEW_PLAN_ONLY"

def labor():
    return dict(scope=SCOPE,fixed_minutes_by_day=[{'day':0,'minutes':20},{'day':10,'minutes':10}],
                minutes_per_contact=10,minutes_per_booking=5,minutes_per_deposit_clearance=4,
                cutoff_review_minutes=7,batch_commit_minutes=11,batch_cancel_minutes=13,
                joint_acceptance_minutes=17,minutes_per_accepted_unit=3,
                joint_payout_minutes=19,minutes_per_payout_unit=2,minutes_per_refunded_unit=9,
                final_review_minutes=15)

def terms():
    return batch_fixture.FixedBatchPilotTest().terms()|{'owner_labor_contract':labor()}

def goal(**updates):
    return batch_fixture.FixedBatchPilotTest().goal(owner_time_budget=dict(scope=BUDGET,total_remaining_minutes=300,
                available_minutes_by_day=[100]*11))|updates

def audit(p=None,g=None):
    return invoke(fixture()[0],[p or terms()],g or goal())['proposals'][0]

class JointBatchOwnerTime(unittest.TestCase):
    def test_exact_event_work_and_all_outcome_envelope(self):
        a=audit();d=a['conditional_batch_pilot_audit'];t=d['owner_time'];e=t['all_outcome_envelope']
        self.assertTrue(d['fits']);self.assertTrue(t['fits'])
        self.assertEqual(t['scenarios']['threshold']['total_minutes'],233)
        self.assertEqual(t['scenarios']['full_retention']['total_minutes'],243)
        self.assertEqual(t['scenarios']['all_conversion']['total_minutes'],247)
        self.assertEqual(t['scenarios']['cutoff_failure']['total_minutes'],197)
        self.assertEqual(t['scenarios']['delivery_rejection_after_commitment']['total_minutes'],279)
        self.assertEqual(e['total_minutes'],279)
        self.assertEqual(e['daily_upper_minutes'][2],24)
        self.assertEqual(e['daily_upper_minutes'][5],60)
        self.assertEqual(e['daily_upper_minutes'][8],15)
        self.assertEqual(e['daily_upper_minutes'][10],10)
        stages={s['id']:s for s in a['conditional_operating_plan']['stages']}
        self.assertEqual(stages['proof_review']['conditional_owner_final_review_minutes'],15)
        self.assertFalse(a['execution_authorized'])

    def test_mixed_clearance_and_untested_cancellation_mixture_block_capacity(self):
        for key,value in [('available_minutes_by_day',[23 if i==2 else 100 for i in range(11)]),
                          ('available_minutes_by_day',[59 if i==5 else 100 for i in range(11)])]:
            g=goal();g['owner_time_budget'][key]=value
            a=audit(g=g);d=a['conditional_batch_pilot_audit']
            self.assertTrue(d['cash_design_fits'])
            self.assertTrue(all(s['fits'] for s in d['owner_time']['scenarios'].values()))
            self.assertFalse(d['owner_time']['all_outcome_envelope']['fits'])
            self.assertFalse(d['fits']);self.assertFalse(d['objective_path_fits'])
            self.assertEqual(a['conditional_operating_plan']['status'],'CONDITIONAL_PATH_BLOCKED')
        g=goal();g['owner_time_budget']['total_remaining_minutes']=278
        d=audit(g=g)['conditional_batch_pilot_audit']
        self.assertFalse(d['owner_time']['scenarios']['delivery_rejection_after_commitment']['fits'])
        self.assertFalse(d['fits'])
        g=goal();g['owner_time_budget']['weekly_windows']=[{'start_day':0,'end_day':6,'remaining_minutes':253},
              {'start_day':7,'end_day':10,'remaining_minutes':100}]
        d=audit(g=g)['conditional_batch_pilot_audit']
        self.assertEqual(d['owner_time']['all_outcome_envelope']['weekly_upper_minutes'][0]['upper_minutes'],254)
        self.assertFalse(d['fits'])

    def test_bounded_exhaustive_workload_oracle(self):
        # Separately enumerate every paid subset, each deposit delay, each
        # possible cancellation/retained subset, and bounded refund/payout
        # timing in the controlled six-contact case. This is not a market or
        # independent reviewer receipt. The oracle does not use cash events.
        import itertools as it
        g=goal();g['owner_time_budget']['weekly_windows']=[
            {'start_day':0,'end_day':6,'remaining_minutes':300},
            {'start_day':7,'end_day':10,'remaining_minutes':300}]
        envelope=audit(g=g)['conditional_batch_pilot_audit']['owner_time']['all_outcome_envelope']
        daily=[0]*11;weekly=[0,0];total=count=0
        for deposits in it.product(*[(-1,d+1,d+2) for d in [0,0,0,1,1,1]]):
            paid=[i for i,v in enumerate(deposits) if v>=0]
            base=[50,30,0,7,0,0,0,0,15,0,10]
            for i in paid:
                base[i//3]+=5;base[deposits[i]]+=4
            for ret_n in [0]+list(range(4,len(paid)+1)):
                for retained in it.combinations(paid,ret_n):
                    refunded=[i for i in paid if i not in retained]
                    for refund_days in it.product([4,5],repeat=len(refunded)):
                        for payout in ([6,7] if ret_n else [None]):
                            actual=base.copy()
                            if ret_n:
                                actual[3]+=11;actual[5]+=17+3*ret_n;actual[payout]+=19+2*ret_n
                            else:actual[3]+=13
                            for d in refund_days:actual[d]+=9
                            count+=1
                            daily=[max(a,b) for a,b in zip(daily,actual)]
                            weekly=[max(weekly[0],sum(actual[:7])),max(weekly[1],sum(actual[7:]))]
                            total=max(total,sum(actual))
        self.assertEqual(count,29673)
        rejection_count=0
        for deposits in it.product(*[(-1,d+1,d+2) for d in [0,0,0,1,1,1]]):
            paid=[i for i,v in enumerate(deposits) if v>=0]
            base=[50,30,0,7,0,0,0,0,15,0,10]
            for i in paid:
                base[i//3]+=5;base[deposits[i]]+=4
            for ret_n in range(4,len(paid)+1):
                for retained in it.combinations(paid,ret_n):
                    early=[i for i in paid if i not in retained]
                    for early_days in it.product([4,5],repeat=len(early)):
                        for late_days in it.product([6,7],repeat=ret_n):
                            actual=base.copy();actual[3]+=11;actual[5]+=17+3*ret_n+13
                            for d in (*early_days,*late_days):actual[d]+=9
                            rejection_count+=1
                            daily=[max(a,b) for a,b in zip(daily,actual)]
                            weekly=[max(weekly[0],sum(actual[:7])),max(weekly[1],sum(actual[7:]))]
                            total=max(total,sum(actual))
        self.assertEqual(rejection_count,130816)
        self.assertEqual((daily,weekly,total),(envelope['daily_upper_minutes'],
            [w['upper_minutes'] for w in envelope['weekly_upper_minutes']],envelope['total_minutes']))

    def test_wrong_scope_incomplete_or_generic_owner_terms_refuse(self):
        for mutation in ('generic','missing','scope','negative','duplicate_day'):
            p=terms()
            if mutation=='generic':p.pop('pilot_design_contract')
            elif mutation=='missing':p['owner_labor_contract'].pop('minutes_per_refunded_unit')
            elif mutation=='scope':p['owner_labor_contract']['scope']='SCALAR'
            elif mutation=='negative':p['owner_labor_contract']['joint_acceptance_minutes']=-1
            else:p['owner_labor_contract']['fixed_minutes_by_day'].append({'day':0,'minutes':1})
            self.assertEqual(audit(p)['verdict'],'INVALID',mutation)
        self.assertEqual(audit(batch_fixture.FixedBatchPilotTest().terms())['verdict'],'INVALID')
        self.assertEqual(audit(terms(),batch_fixture.FixedBatchPilotTest().goal())['verdict'],'INVALID')

    def test_fixed_review_and_reconciliation_follow_failed_cutoff_too(self):
        a=audit(batch_fixture.FixedBatchPilotTest().terms(),batch_fixture.FixedBatchPilotTest().goal())
        stages={s['id']:s for s in a['conditional_operating_plan']['stages']}
        self.assertEqual(stages['proof_review']['depends_on'],['batch_cutoff'])
        self.assertEqual(stages['proof_review']['required_resolutions_by_cutoff_branch']['CANCELLED'],
                         ['refund_all_deposits_or_record_none','delivery_and_payout_not_applicable'])
        self.assertIn('NO_SUCCESS_PREREQUISITE',stages['proof_review']['resolution_rule'])
        self.assertEqual(stages['reconcile']['depends_on'],['proof_review'])
        self.assertEqual(stages['reconcile']['depends_on_any'],[])
        self.assertEqual(a['conditional_batch_pilot_audit']['scenarios']['cutoff_failure']['fulfilled_units'],0)
        self.assertFalse(a['execution_authorized'])

    def test_exact_review_binds_budget_workload_and_review(self):
        state,_,base=fixture();p=terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[p],goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertEqual(req['local_terms']['owner_labor_contract']['proposed_value'],labor())
        self.assertIn('translation:owner_time',req['review_response_schema']['checks'])
        shape=synthetic_pass_shape(req)
        self.assertTrue(integration.validate_plan_review_response(req,shape)['valid_response'])
        self.assertFalse(integration.validate_plan_review_response(req,shape)['translation_verified'])
        for change in ('audit','budget','labor','omit_check','timeline'):
            bad=copy.deepcopy(req);a=bad['local_plan_audit']
            if change=='audit':a['conditional_batch_pilot_audit']['owner_time']['all_outcome_envelope']['total_minutes']=0
            elif change=='budget':bad['objective']['owner_time_budget']['total_remaining_minutes']=1
            elif change=='labor':bad['proposed_local_inputs']['owner_labor_contract']['final_review_minutes']=0
            elif change=='omit_check':bad['required_independent_checks'].pop('owner_time')
            else:next(s for s in a['conditional_operating_plan']['stages'] if s['id']=='proof_review')['conditional_owner_final_review_minutes']=0
            bad['local_plan_audit_sha256']=integration.fingerprint(a);repack(bad)
            self.assertFalse(integration.validate_plan_review_response(bad,synthetic_pass_shape(bad))['valid_response'],change)

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unpriced_batch_cannot_become_time_feasible(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(path.read_text())['investigations']['dossiers']['pooled_local_advertising'][0]
        inputs={i['name']:i for i in d['model']['inputs']}
        self.assertEqual(d['verdict'],'OPEN');self.assertIsNone(inputs['ad_slot_price']['low'])
        p=terms();p['price']=inputs['ad_slot_price']['low'];p['batch_contract']['shared_fulfillment_cost']=None
        out=invoke(path,[p],goal())
        self.assertEqual(out['proposals'][0]['verdict'],'MISSING_INPUTS')
        self.assertIsNone(out['gb2_integration']['selected_plan']);self.assertFalse(out['execution_authorized'])
