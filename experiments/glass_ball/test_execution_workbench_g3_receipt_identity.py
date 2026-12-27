"""Controlled G3 identity collisions; no receipt truth or external actions."""
import unittest
from decimal import Decimal
from test_execution_workbench_g3_receipt_window import case,result,FIXTURES,INSIDE,row
from execution_workbench_g3 import review_g3_cohort_records


def duplicates():
    return [row(id='fixture_duplicate_payment',kind='CUSTOMER_PAYMENT',amountCents=10000,
                occurredAt=INSIDE,createdAt=INSIDE,idempotencyKeySha256='6'*64),
            row(id='fixture_duplicate_settlement',kind='SETTLEMENT',amountCents=10000,
                occurredAt=INSIDE,createdAt=INSIDE,fundsAvailableAt=INSIDE,idempotencyKeySha256='7'*64)]


def fixture(scope,**kwargs):
    opts=dict(payment=INSIDE,settlement=INSIDE,availability=INSIDE,declared='200',extras=duplicates())
    return case(scope,**dict(opts,**kwargs))


def trace(scope):
    args=fixture(scope);out=result(args);money=out['money_review'];r=out['record_review'];comp=out['conditional_comparison']
    # Competent manual exact scoped grouping: never decide whether rows are duplicates or split events.
    from collections import defaultdict
    groups=defaultdict(list)
    for item in args[4][0]['rows']:
        if item['kind'] in ('CUSTOMER_PAYMENT','SETTLEMENT'):
            groups[item['kind'],item['verifiedReferenceSha256']].append(item['id'])
    expected={tuple(sorted(ids)) for ids in groups.values() if len(ids)>1}
    tasks=[t for t in out['review_tasks'] if t['action']=='RECONCILE_MONEY_RECEIPT_IDENTITY']
    actual={tuple(sorted(t['scope']['row_ids'])) for t in tasks}
    return dict(fixture=scope[0],false_comparison=comp is not None,record_comparison=r['conditional_comparison'] is not None,
        cleared_net_cash=None if comp is None else comp['arms']['control']['cleared_net_cash'],
        expected_reconciliation_groups=sorted(expected),actual_reconciliation_groups=sorted(actual),
        manual_group_parity=actual==expected,retained_rows=len(money['row_reviews']),units=len(r['unit_reviews']),
        held_cents=[money['units'][0]['held_allocated_cents'][k] for k in ('CUSTOMER_PAYMENT','SETTLEMENT')],
        all_external_authority_false=not out['actual_receipts_authenticated'] and not out['execution_authorized'])


class MoneyReceiptIdentity(unittest.TestCase):
    def test_four_mechanisms_hold_conditional_comparison_and_exact_groups(self):
        for scope in FIXTURES:
            with self.subTest(scope=scope):
                t=trace(scope)
                self.assertFalse(t['false_comparison'])
                self.assertFalse(t['record_comparison'])
                self.assertTrue(t['manual_group_parity'])
                self.assertEqual(t['retained_rows'],4)
                self.assertEqual(t['units'],2)
                self.assertEqual(t['held_cents'],[20000,20000])
                self.assertTrue(t['all_external_authority_false'])
                args=fixture(scope);out=result(args)
                self.assertEqual(out['review_route'],'RECONCILE_MONEY_RECEIPT_IDENTITY')
                self.assertEqual(review_g3_cohort_records(*args[:6],args[-1])['review_route'],out['review_route'])
                fields=out['record_review']['unit_reviews'][0]['field_reviews']
                for field in ('customer_payments','settled_receipts'):
                    self.assertEqual(fields[field]['status'],'MONEY_RECEIPT_IDENTITY_REVIEW_REQUIRED')
                    self.assertEqual(len(fields[field]['receipt_identity_review_row_ids']),2)
                for task in [t for t in out['review_tasks'] if t['action']=='RECONCILE_MONEY_RECEIPT_IDENTITY']:
                    self.assertEqual(task['consumer_unit_ids'],['fixture_a'])
                    self.assertEqual({r['row_id'] for r in task['scope']['rows']},set(task['scope']['row_ids']))
                    self.assertTrue(all(r['allocations'] for r in task['scope']['rows']))
    def test_unallocated_collision_and_cross_kind_idempotency(self):
        r=result(fixture(FIXTURES[0],allocate=False))
        self.assertIsNone(r['conditional_comparison'])
        self.assertTrue(all(x['unallocated_cents']==10000 for x in r['money_review']['row_reviews']))
        # Cross-kind shared verified reference alone is normal; identical idempotency key is not.
        r=result(fixture(FIXTURES[0],extras=[],declared='100'))
        self.assertIsNotNone(r['conditional_comparison'])
        self.assertEqual(r['money_review'].get('receipt_identity_review_groups',[]),[])
        extra=row(id='fixture_cost_same_key',kind='COST',amountCents=500,occurredAt=INSIDE,
                  createdAt=INSIDE,idempotencyKeySha256='1'*64,verifiedReferenceSha256='a'*64)
        r=result(fixture(FIXTURES[0],extras=[extra],declared='100'))
        self.assertIsNone(r['conditional_comparison'])
        self.assertEqual(r['record_review']['unit_reviews'][0]['field_reviews']['paid_costs']['status'],'MONEY_RECEIPT_IDENTITY_REVIEW_REQUIRED')
        group=r['money_review']['receipt_identity_review_groups'][0]
        self.assertEqual(group['flag'],'DUPLICATE_IDEMPOTENCY_KEY')
        self.assertEqual(set(group['row_ids']),{'fixture_payment','fixture_cost_same_key'})
    def test_disjoint_clean_receipt_amount_and_zero_remain_conditional_not_proof(self):
        clean=[row(id='fixture_clean_payment',kind='CUSTOMER_PAYMENT',amountCents=10000,
                   occurredAt=INSIDE,createdAt=INSIDE,idempotencyKeySha256='8'*64,verifiedReferenceSha256='b'*64),
               row(id='fixture_clean_settlement',kind='SETTLEMENT',amountCents=10000,
                   occurredAt=INSIDE,createdAt=INSIDE,fundsAvailableAt=INSIDE,idempotencyKeySha256='9'*64,verifiedReferenceSha256='c'*64)]
        r=result(fixture(FIXTURES[0],extras=duplicates()+clean,declared='100'))
        self.assertEqual(Decimal(r['conditional_comparison']['arms']['control']['cleared_net_cash']),Decimal('100'))
        self.assertEqual(r['money_review']['units'][0]['context_allocated_cents']['SETTLEMENT'],10000)
        self.assertEqual(r['money_review']['units'][0]['held_allocated_cents']['SETTLEMENT'],20000)
        self.assertEqual(len([t for t in r['review_tasks'] if t['action']=='RECONCILE_MONEY_RECEIPT_IDENTITY']),2)
        self.assertFalse(r['actual_receipts_authenticated'])
        r=result(fixture(FIXTURES[0],declared='0'))
        self.assertEqual(Decimal(r['conditional_comparison']['arms']['control']['cleared_net_cash']),Decimal('0'))
        self.assertEqual(len([t for t in r['review_tasks'] if t['action']=='RECONCILE_MONEY_RECEIPT_IDENTITY']),2)

if __name__=='__main__':unittest.main()
