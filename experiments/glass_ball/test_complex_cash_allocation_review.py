"""Controlled complex translation receipt claims; no actual supplier or cash proof."""
import copy
import unittest
import plan_integration as p
from test_plan_review_response import synthetic_pass_shape, translation_case
from test_cash_allocation_review import funded_fit
from test_standing_cash import schedule
from test_plan_integration import invoke, fixture
from test_structural import GOAL
import test_batch_cash
import test_recurring_cash
from planning import PARTIAL_REFUND_SCOPE


def standing_translation():
    s,proposal,g,_=funded_fit()
    proposal.update(acquisition_cost_per_contact=1,
       acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS',
       standing_cost_contract=schedule(('bridge-charge-1',0,12),('bridge-charge-2',3,8)),
       fee_rate=.02,cost_per_sale=602,setup_cost=15)
    return invoke(s,[proposal],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']


class ComplexCashAllocationReview(unittest.TestCase):
    def test_source_role_cannot_translate_revenue_to_expense_or_expense_to_revenue(self):
        req=translation_case();response=synthetic_pass_shape(req)
        self.assertTrue(p.validate_plan_review_response(req,response)['valid_response'])
        for key,term in [('source:price','cost_per_sale'),('source:fulfillment','price'),('source:overhead','collection_days')]:
            with self.subTest(key=key,term=term):
                bad=copy.deepcopy(response);bad['checks'][key]['mapped_local_terms']=[term]
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        bad=copy.deepcopy(response)
        bad['checks']['source:price'].update(status='NOT_APPLICABLE',mapped_local_terms=[])
        self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])

    def test_complex_local_expense_requires_event_amount_and_distinct_lines(self):
        req=standing_translation();good=synthetic_pass_shape(req)
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        # Legacy synthetic PASS shape did not state a single local cash event.
        check=good['checks']['translation:costs']
        missing=copy.deepcopy(good);missing['checks']['translation:costs']['cash_allocations']=[]
        self.assertFalse(p.validate_plan_review_response(req,missing)['valid_response'])
        if not check['cash_allocations']:return
        for change in ('duplicate','wrong_day','wrong_unit','wrong_fee','missing_standing','wrong_amount','unbound_local','wrong_timing_digest'):
            with self.subTest(change=change):
                bad=copy.deepcopy(good);rows=bad['checks']['translation:costs']['cash_allocations']
                first=next(x for x in rows if x['event_id']=='standing:bridge-charge-1')
                second=next(x for x in rows if x['event_id']=='standing:bridge-charge-2')
                fee=next(x for x in rows if x['event_id']=='fee_rate')
                if change=='duplicate':second.update(receipt=first['receipt'],line_locator=first['line_locator'])
                elif change=='wrong_day':first['event_scope']['due_day']=3
                elif change=='wrong_unit':fee['event_scope']['basis']='principal borrowed'
                elif change=='wrong_fee':fee['amount']='0.02'
                elif change=='missing_standing':rows.remove(second)
                elif change=='wrong_amount':first['amount']='11'
                elif change=='wrong_timing_digest':fee['event_scope']['timing_terms_sha256']='0'*64
                else:bad['checks']['local:standing_cost_contract']['support_evidence']=[]
                self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        # Same document can legitimately itemize a single local obligation.
        distinct=copy.deepcopy(good)
        rows=distinct['checks']['translation:costs']['cash_allocations']
        direct=next(x for x in rows if x['event_id']=='cost_per_sale')
        direct['amount']='300'
        rows.append(dict(direct,amount='302',line_locator='distinct-supplier-cost-line'))
        self.assertTrue(p.validate_plan_review_response(req,distinct)['valid_response'])
        # Reusing that line for a different obligation remains invalid even
        # if attached to both corresponding local check receipts.
        duplicate=copy.deepcopy(distinct)
        rows=duplicate['checks']['translation:costs']['cash_allocations']
        direct=next(x for x in rows if x['event_id']=='cost_per_sale')
        fee=next(x for x in rows if x['event_id']=='fee_rate')
        duplicate['checks']['local:fee_rate']['support_evidence'].append(direct['receipt'])
        fee.update(receipt=direct['receipt'],line_locator=direct['line_locator'])
        self.assertFalse(p.validate_plan_review_response(req,duplicate)['valid_response'])
        out=p.validate_plan_review_response(req,good)
        self.assertFalse(out['translation_verified']); self.assertFalse(out['execution_authorized'])

    def test_batch_and_recurring_keep_their_distinct_commitment_units(self):
        state,_,proposal=fixture()
        batch=test_batch_cash.BatchCashTest().terms()['batch_contract']
        batch['partial_refund_contract']={'scope':PARTIAL_REFUND_SCOPE,
            'cancelled_paid_units_at_cutoff':1,'partial_refund_days':1,'refund_fee_per_unit':3}
        base=dict(proposal,batch_contract=batch,customer_prepay=True)
        g=dict(GOAL,cap=3000,starting_cash=3000,preproof_cap=1000,deadline_days=60)
        req=invoke(state,[base],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        events=req['review_response_schema']['cash_allocation_contract']['complex_local']['events']
        self.assertEqual(events['batch_contract.shared_fulfillment_cost']['amount'],'200')
        self.assertEqual(events['batch_contract.shared_fulfillment_cost']['event_scope']['basis'],'expense_once_per_committed_joint_batch')
        refund='batch_contract.partial_refund_contract.refund_fee_per_unit'
        self.assertEqual(events[refund]['amount'],'3')
        self.assertEqual(events[refund]['event_scope']['basis'],'additional_expense_per_fully_refunded_unit')
        good=synthetic_pass_shape(req)
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        bad=copy.deepcopy(good)
        row=next(x for x in bad['checks']['translation:costs']['cash_allocations'] if x['event_id']==refund)
        row['event_scope']['basis']='expense_once_per_committed_joint_batch'
        self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        _,_,proposal=fixture()
        proposal.update({k:v for k,v in test_recurring_cash.proposal().items()
                         if k not in ('mechanism','buyer','offer','acquisition','fulfillment')})
        req=invoke(state,[proposal],test_recurring_cash.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        contract=req['review_response_schema']['cash_allocation_contract']['complex_local']
        self.assertEqual(contract['events']['cost_per_sale']['event_scope']['basis'],'expense_per_committed_service_period_unit')
        self.assertEqual(len(contract['timing_terms']['recurring_contract.periods']),3)
        good=synthetic_pass_shape(req)
        self.assertTrue(p.validate_plan_review_response(req,good)['valid_response'])
        changed=copy.deepcopy(proposal);changed['recurring_contract']['periods'][2]['renewal_fraction']=0
        new=invoke(state,[changed],test_recurring_cash.goal())['proposals'][0]['gb2_binding']['source_to_local_translation_request']
        self.assertNotEqual(new['review_response_schema']['cash_allocation_contract']['complex_local']['events']['cost_per_sale']['event_scope']['timing_terms_sha256'],
                            contract['events']['cost_per_sale']['event_scope']['timing_terms_sha256'])
        self.assertFalse(p.validate_plan_review_response(new,good)['valid_response'])

if __name__=='__main__':unittest.main()
