"""Controlled matched originals; actual historical aggregate negative only."""
import json
import unittest
from test_whole_plan_ready import complete_inputs
from test_whole_plan_recovery import case, projection
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, checked, diagnostic_only, role, bind_roles
from test_acquisition_event_lineage import encode
from planning import DELIVERY_SCOPE


def contract(a, c):
    return dict(scope=DELIVERY_SCOPE,acceptance_lag_days=a,
                post_acceptance_clearance_days=c,late_clearance_sensitivity_days=1)


class DeliveryRoleClock(unittest.TestCase):
    def test_delayed_commitment_and_acceptance_hidden_by_early_clearance(self):
        # Model: accepted on booking day, cleared next day. Controlled
        # originals now say both commitment and acceptance occur next day,
        # with zero clearance delay. Overall collection time still matches.
        f,doc,_,original=complete_inputs()
        raw=original.splitlines()[:-len(doc['transaction_events'])]
        for e in doc['transaction_events']:
            if e['event_id'] in ('commit-0','accept-0'):
                e.update(on='2026-12-03',recorded_on='2026-12-03')
        doc['prospects'][0]['accepted'].update(on='2026-12-03',recorded_on='2026-12-03')
        for i,line in enumerate(raw):
            record=json.loads(line)
            if record.get('event_id')=='accept-0':
                record.update(on='2026-12-03',recorded_on='2026-12-03')
                raw[i]=encode(record)
        src,raw=bind_roles(doc,b'\n'.join(raw)+b'\n')
        run,manifest=case(f,encode(doc),(src,raw),all_receipts=True)
        out=run(manifest,whole_request=True,whole_task=True)
        current=out['current_result'];b,q=projection(current)
        self.assertEqual(b['matched_count'],b['required_count'])
        tx=b['acquisition_cohort_arithmetic']['transaction_role_timing']
        self.assertEqual(tx['lineage']['matched_count'],10)
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        delayed=[v for v in tx['clock_checks'] if v['transaction_id']=='txn-0' and v['discrepancy']]
        self.assertEqual([(r['anchor'],r['stage'],r['bound_days'],r['observed_days']) for r in delayed],
                         [('BOOKING','ACCEPTANCE',0,1)])
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertIsNone(out['whole_review_request']);self.assertIsNone(out['whole_review_task'])
        self.assertIsNone(current['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])

    def test_payer_separate_acceptance_and_clearance_clocks(self):
        for route,kind,cls in (
            ('BUYER_PAYS_VENDOR_DIRECT','DIRECT_VENDOR_PAYMENT','OUTSIDE_OPERATOR_CASH'),
            ('COORDINATOR_BEAR_UNREIMBURSED','VENDOR_EXPENSE','OPERATOR_EXPENSE'),
            ('COORDINATOR_ADVANCES_REIMBURSED','VENDOR_ADVANCE','OPERATOR_PRINCIPAL_DISBURSEMENT')):
            f=fixture(collection_days=5);doc,raw=controlled(f)
            scope=doc['cohort_scope'];scope['model_mode']='payer_route_one_off'
            scope['stage_timing_terms'].update({'payer_route_contract.route':route,
                'payer_route_contract.vendor_amount_per_sale':'8.25','customer_prepay':False,
                'delivery_contract':contract(2,3)})
            doc['transaction_events'][-1].update(role='FEE_CLEARANCE',cash_class='OWN_EARNED_FEE',amount='900')
            doc['transaction_events'].append(role('vendor-0',kind,'2026-12-03',amount='8.25',cash_class=cls))
            if route=='COORDINATOR_ADVANCES_REIMBURSED':
                scope['stage_timing_terms']['payer_route_contract.reimbursement_lag_days']=2
                doc['transaction_events'].append(role('principal-0','PRINCIPAL_REIMBURSEMENT','2026-12-05',amount='8.25',cash_class='PRINCIPAL_RECOVERY'))
            with self.subTest(route=route):
                ok=diagnostic_only(doc,raw)
                self.assertEqual(ok['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
                self.assertEqual(ok['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
                for a,c,anchor,stage in ((0,5,'SUPPLIER_COMMITMENT','ACCEPTANCE'),(5,0,'ACCEPTANCE','FEE_CLEARANCE')):
                    scope['stage_timing_terms']['delivery_contract']=contract(a,c)
                    tx=diagnostic_only(doc,raw)
                    self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
                    self.assertTrue(any(x['anchor']==anchor and x['stage']==stage and x['discrepancy'] for x in tx['clock_checks']))
                    self.assertFalse(tx['execution_authorized'])
                scope['stage_timing_terms']['delivery_contract']=contract(2,3)
                doc['transaction_events']=[e for e in doc['transaction_events'] if e['role']!='SUPPLIER_COMMITMENT']
                tx=diagnostic_only(doc,raw)
                self.assertEqual(tx['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
                self.assertTrue(any(x['anchor']=='SUPPLIER_COMMITMENT' and x['stage']=='ACCEPTANCE' for x in tx['unresolved_clocks']))

    def test_real_aggregate_remains_unresolved_not_a_transaction(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        tx=checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)
        self.assertEqual(tx['status'],'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
        self.assertFalse(tx['execution_authorized'])


if __name__=='__main__':unittest.main()
