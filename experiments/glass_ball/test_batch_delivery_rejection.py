"""No live delivery/paid outcome; controlled adverse-path and immutable real negative."""
from decimal import Decimal as D
import json, os, unittest
from pathlib import Path
import test_batch_cash as batch_cash
import test_fixed_batch_pilot as fixed_batch
from test_plan_integration import fixture, invoke
from test_structural import GOAL

class BatchDeliveryRejection(unittest.TestCase):
    def test_generic_retains_committed_costs_and_refunds_at_failure(self):
        h=batch_cash.BatchCashTest()
        a=h.audit(h.terms(),dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6))
        r=a['conditional_batch_audit']['delivery_rejection_after_hypothetical_cutoff_approval']
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUNDED')
        self.assertEqual(D(r['total_spend']),270)
        self.assertEqual(D(r['net_cash']),-270)
        self.assertEqual(D(r['refunds_paid']),600)
        self.assertEqual(r['fulfilled_units'],0)
        self.assertEqual(D(r['collected_cash']),0)
        self.assertFalse(r['meets_target'])
        self.assertFalse(r['execution_authorized'])
        self.assertEqual([e['day'] for e in r['events'] if e['action']=='REJECT_JOINT_DELIVERY'],[5])
        self.assertEqual([e['day'] for e in r['events'] if e['action']=='FULL_REFUND'],[6])
        self.assertTrue(all(D(e['raw_cleared_deposits'])==D(e['refunds_paid'])+D(e['outstanding_refundable_cash']) for e in r['events']))
        # No imaginary refund or cash clearance when the deadline arrives first.
        b=h.audit(h.terms(refund_days=3),dict(GOAL,target=300,cap=300,preproof_cap=40,starting_cash=300,deadline_days=6))
        r=b['conditional_batch_audit']['delivery_rejection_after_hypothetical_cutoff_approval']
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUND_OUTSTANDING')
        self.assertEqual(D(r['outstanding_refundable_cash']),600)

    def test_fixed_full_rejection_is_included_and_late_liability_holds(self):
        h=fixed_batch.FixedBatchPilotTest();a=h.audit()
        d=a['conditional_batch_pilot_audit']
        r=d['scenarios']['delivery_rejection_after_commitment']
        self.assertEqual((r['paid_units'],r['fulfilled_units'],r['refunded_units']),(6,0,6))
        self.assertEqual(D(r['net_cash']),-288)
        self.assertTrue(d['fits'])  # adverse loss bounded under declared envelope, not successful target
        self.assertEqual(d['adverse_timeline']['post_commitment_rejection_refund_day'],7)
        self.assertFalse(r['meets_target'])
        p=h.terms();p['pilot_design_contract']['observation_cutoff_day']=6
        p['pilot_design_contract']['late_payout_days']=0
        a=h.audit(p)
        self.assertFalse(a['conditional_batch_pilot_audit']['fits'])
        self.assertIn('OBSERVATION_CUTOFF_CENSORS_ACCEPTANCE_PAYOUT_OR_REFUND',a['conditional_batch_pilot_audit']['failures'])

    def test_partial_refund_then_rejection_retains_unit_and_fee_cost_once(self):
        h=fixed_batch.FixedBatchPilotTest();p=h.terms()
        a=h.audit(p,cap=500,preproof_cap=500,starting_cash=500)
        r=a['conditional_batch_audit']['delivery_rejection_no_proof_release']
        self.assertEqual(r['terminal_status'],'REJECTED_DELIVERY_REFUNDED')
        self.assertEqual(r['refunded_units'],r['paid_units'])
        self.assertEqual(D(r['refund_fee_spend']),D(2)*r['paid_units'])
        self.assertEqual(D(r['refund_fee_reserve']),0)
        self.assertEqual(sum(e['action']=='COMMIT_BATCH' for e in r['events']),1)
        self.assertGreaterEqual(D(r['total_spend']),200)
        self.assertTrue(all(D(e['available_cash_after_all_reserves'])>=0 for e in r['events']))
        # Exact accounting and monotonically ordered snapshots on the rejected path.
        self.assertEqual([e['day'] for e in r['events']],sorted(e['day'] for e in r['events']))
        self.assertTrue(all(D(e['raw_cleared_deposits'])==D(e['refunds_paid'])+D(e['outstanding_refundable_cash']) for e in r['events']))

    def test_whole_batch_review_requires_specific_rejection_proof(self):
        import plan_integration as integration
        from test_plan_review_response import synthetic_pass_shape
        h=fixed_batch.FixedBatchPilotTest(); state,_,base=fixture();p=h.terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[p],h.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        key='translation:delivery_rejection'
        self.assertIn(key,req['review_response_schema']['checks'])
        response=synthetic_pass_shape(req)
        self.assertTrue(integration.validate_plan_review_response(req,response)['valid_response'])
        response['checks'].pop(key)
        self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])

    def test_real_latest_advertising_dossier_never_becomes_a_qualified_plan(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        d=json.loads(path.read_text())['investigations']['dossiers']['pooled_local_advertising'][-1]
        i={r['name']:r for r in d['model']['inputs']}
        self.assertEqual(d['verdict'],'OPEN')
        self.assertEqual((i['ad_slot_price']['low'],i['all_inclusive_per_home']['low'],i['homes_in_mailing']['low']),(397,0.6,5000))
        self.assertIsNone(i['payment_fee_rate']['low'])
        # Actual recorded unknowns remain unknown, no fabricated market completion.
        p=batch_cash.BatchCashTest().terms(shared_fulfillment_cost=None)
        p.update(price=i['ad_slot_price']['low'],fee_rate=i['payment_fee_rate']['low'])
        x=invoke(path,[p],dict(GOAL,target=100,cap=4000,preproof_cap=4000,starting_cash=4000,deadline_days=10))
        self.assertEqual(x['proposals'][0]['verdict'],'MISSING_INPUTS')
        self.assertEqual(x['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(x['gb2_integration']['selected_plan'])
        self.assertFalse(x['execution_authorized'])

if __name__=='__main__':unittest.main()
