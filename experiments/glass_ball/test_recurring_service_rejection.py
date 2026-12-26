"""Controlled adverse scenarios; actual periodic commercial dossier stays unresolved."""
from decimal import Decimal as D
import os,json,unittest
from pathlib import Path
from goal2_captured_dossiers import historical_dossier
import test_recurring_cash as r
import test_fixed_recurring_pilot as f
from test_plan_integration import fixture,invoke
from test_plan_review_response import synthetic_pass_shape
import plan_integration as integration

class RecurringServiceRejection(unittest.TestCase):
    def test_initial_rejection_is_not_no_conversion_or_free_work(self):
        a=r.audit()['conditional_recurring_audit']
        s=a['delivery_rejection_initial_no_release']
        self.assertEqual([p['committed_units'] for p in s['periods']],[3,0,0])
        self.assertEqual([p['rejected_units'] for p in s['periods']],[3,0,0])
        self.assertEqual(D(s['collected_cash']),0)
        self.assertEqual(D(s['net_cash']),-82)
        self.assertEqual(D(s['unpaid_committed_expense']),0)
        self.assertEqual([e['day'] for e in s['events'] if e['action']=='REJECT_SERVICE'],[4])
        self.assertFalse(s['meets_target'])

    def test_fixed_renewal_rejection_keeps_prior_receipts_and_stops_later_commitments(self):
        a=r.audit(f.terms(),f.g())
        design=a['conditional_recurring_pilot_audit']
        s=design['scenarios']['service_rejection_period_1']
        self.assertEqual([p['committed_units'] for p in s['periods']],[4,3,0])
        self.assertEqual([p['cleared_units'] for p in s['periods']],[4,0,0])
        self.assertEqual([p['rejected_units'] for p in s['periods']],[0,3,0])
        self.assertEqual(D(s['collected_cash']),400)
        self.assertEqual(D(s['committed_spend']),182)
        self.assertEqual(D(s['net_cash']),218)
        self.assertFalse(s['meets_fixed_thresholds'])
        self.assertEqual(s['stopped_after_period_id'],'renew1')
        self.assertFalse(a['execution_authorized'])
        self.assertTrue(design['fits'])

    def test_positive_prior_cash_does_not_prove_failed_final_renewal(self):
        a=r.audit(f.terms(),f.g())
        s=a['conditional_recurring_pilot_audit']['scenarios']['full_cohort_service_rejection_period_2']
        self.assertTrue(s['meets_target'])
        self.assertEqual(D(s['net_cash']),758)
        self.assertFalse(s['meets_fixed_thresholds'])
        self.assertEqual(s['stopped_after_period_id'],'renew2')
        self.assertEqual(sum(D(e['commitment_delta']) for e in s['events']),D(s['committed_spend']))
        event=next(e for e in s['events'] if e['action']=='REJECT_SERVICE')
        self.assertEqual(D(event['commitment_delta']),-30)  # contingent $5 fee x 6, not supplier cost
        self.assertEqual(D(event['receipt_delta']),0)
        self.assertEqual(D(s['unpaid_committed_expense']),0)
        self.assertFalse(a['execution_authorized'])

    def test_rejection_work_and_standing_liability_survive_stop(self):
        import test_recurring_owner_time as owner
        from test_standing_cash import schedule
        p=owner.p();p['standing_cost_contract']=schedule(('standing',24,20))
        p['pilot_design_contract']['max_committed_expense']=492
        a=r.audit(p,owner.goal(preproof_cap=492,starting_cash=492))
        d=a['conditional_recurring_pilot_audit']
        s=d['scenarios']['service_rejection_period_1']
        self.assertEqual(D(s['standing_cost_spend']),20)
        self.assertEqual(D(s['net_cash']),198)
        self.assertEqual([row['committed_units'] for row in s['periods']],[4,3,0])
        self.assertTrue(any(e['action']=='PAY_STANDING_COST' and e['day']==24 for e in s['events']))
        work=d['owner_time']['scenarios']['service_rejection_period_1']
        self.assertEqual(work['minutes_by_day'][12],45)
        self.assertEqual(work['minutes_by_day'][15],0)
        self.assertEqual(work['minutes_by_day'][23],15)
        self.assertTrue(work['fits'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'exact immutable paid ledger required')
    def test_actual_generator_and_boiler_inputs_remain_unknown(self):
        path=Path(os.environ['GOAL2_REAL_LEDGER'])
        docs=json.loads(path.read_text())['investigations']['dossiers']
        for name,k in [('emergency_generator_monthly_test','rev'),('boiler_annual_safety_inspection','rev_price')]:
            d=historical_dossier(docs,name);terms={i['name']:i for i in d['model']['inputs']}
            self.assertIsNone(terms[k]['low'])
            p=r.proposal(price=terms[k]['low'])
            out=invoke(path,[p],r.goal())
            self.assertEqual(out['proposals'][0]['verdict'],'MISSING_INPUTS')
            self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
            self.assertIsNone(out['gb2_integration']['selected_plan'])
            self.assertFalse(out['execution_authorized'])

    def test_rejection_receipt_is_required_even_when_review_shape_looks_complete(self):
        state,_,base=fixture();p=f.terms()
        p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
        req=invoke(state,[p],f.g())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        key='translation:service_rejection'
        self.assertIn(key,req['review_response_schema']['checks'])
        response=synthetic_pass_shape(req)
        self.assertTrue(integration.validate_plan_review_response(req,response)['valid_response'])
        response['checks'].pop(key)
        self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])

if __name__=='__main__':unittest.main()
