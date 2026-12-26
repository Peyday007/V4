"""Controlled complete declared cohort, including exact original-line roles.
No authenticated evidence, buyer identity, approval or execution inferred.
"""
import copy, hashlib, json, unittest
from test_whole_plan_recovery import complete_fixture, case, projection
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE, event
from test_acquisition_dated_pool import date_on, AV
from test_acquisition_event_lineage import ref, encode, bind
from test_acquisition_role_clock import role, bind_roles
import acquisition_cohort as ac

def complete_inputs(*,fault=None):
    f=complete_fixture()
    scope=copy.deepcopy(f[4]['current_request']['review_response_schema']['checks'][f[5]]['cohort_scope'])
    d='2026-12-02'; clear='2026-12-03'
    rows=[];events=[];roles=[]
    for i in range(20):
        buyer=f'controlled-buyer-{i}'
        row=dict(buyer_id=buyer,delivery_status='DELIVERED',contact=event(f'contact-{i}',d),
                 reply=event(f'reply-{i}',d) if i<4 else None,
                 paid=event(f'paid-{i}',d) if i<2 else None,
                 accepted=event(f'accept-{i}',d) if i<2 else None,
                 cleared=event(f'clear-{i}',clear) if i<2 else None,refund=None)
        if fault=='late_clearance' and i==0:row['cleared']=event('clear-0','2026-12-05')
        if fault=='missing_acceptance' and i==0:row['accepted']=None
        if fault=='refund' and i==0:row['refund']=event('refund-0','2026-12-04')
        rows.append(row)
        for stage in ac.EVENTS:
            e=row[stage]
            if e is not None:events.append(dict(protocol=ac.OCCURRENCE_PROTOCOL,cohort_id='controlled-cohort',
                cohort_scope_sha256=hashlib.sha256(ac.canonical(scope)).hexdigest(),buyer_id=buyer,
                delivery_status='DELIVERED' if stage=='contact' else None,stage=stage,event_id=e['id'],
                on=e['on'],recorded_on=e['recorded_on']))
        if i<2:
            def r(e,k,day,**kw):return role(e,k,day,transaction_id=f'txn-{i}',buyer_id=buyer,paid_id=f'paid-{i}',**kw)
            roles.extend([r(f'book-{i}','BOOKING',d),r(f'paid-{i}','PAID_ORDER',d),
                          r(f'commit-{i}','SUPPLIER_COMMITMENT',d)])
            if row['accepted']:roles.append(r(f'accept-{i}','ACCEPTANCE',d))
            roles.append(r(f'clear-{i}','SALE_CLEARANCE',row['cleared']['on'],
                amount='100' if fault=='cash' and i==0 else '900',cash_class='UNRESTRICTED_SALE_CASH'))
            if row['refund']:roles.append(r('refund-0','REFUND','2026-12-04',amount='900',cash_class='CUSTOMER_REFUND'))
    pool=[f'controlled-future-{i}' for i in range(100)]
    doc=dict(protocol=ac.PROTOCOL,cohort_scope=scope,cohort_id='controlled-cohort',
             first_contact_on=d,last_contact_on=d,observed_through='2026-12-24',
             prospects=rows,remaining_reachable_ids=pool)
    doc['remaining_availability']=[dict(buyer_id=b,available_from=date_on(doc,1 if fault=='dated_short' else 0),
        available_through=date_on(doc,1 if fault=='dated_short' else 0),recorded_on=date_on(doc,0)) for b in pool]
    av=[dict(protocol=AV,cohort_id=doc['cohort_id'],cohort_scope_sha256=hashlib.sha256(ac.canonical(scope)).hexdigest(),**r)
        for r in doc['remaining_availability']]
    raw=b'\n'.join(encode(r) for r in events+av)+b'\n'
    src,_=bind(doc,events,raw)
    doc['availability_receipts']=[dict(buyer_id=r['buyer_id'],receipt=src,line_locator=f'lines:{i}-{i}')
                                  for i,r in enumerate(av,len(events)+1)]
    doc['transaction_events']=roles
    src,raw=bind_roles(doc,raw,wrong_raw=ACTUAL_AGGREGATE if fault=='actual_aggregate_as_lines' else None)
    if fault=='availability_line':doc['availability_receipts'][0]['line_locator']=doc['availability_receipts'][1]['line_locator']
    if fault=='missing_role':doc['transaction_receipts'].pop()
    return f,doc,src,raw

def full_run(fault=None):
    f,doc,src,raw=complete_inputs(fault=fault)
    run,m=case(f,encode(doc),(src,raw),all_receipts=True)
    out=run(m); b,q=projection(out)
    return out,b,q

class WholePlanReady(unittest.TestCase):
    def test_complete_typed_exact_input_reaches_independent_challenge_only(self):
        out,b,q=full_run()
        c=b['acquisition_cohort_arithmetic']
        self.assertEqual(b['matched_count'],b['required_count'])
        self.assertEqual(c['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
        self.assertEqual(c['dated_availability']['status'],'DECLARED_DATED_MATCH_ONLY')
        self.assertEqual(c['transaction_role_timing']['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
        self.assertEqual(c['transaction_role_timing']['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
        self.assertEqual(q['status'],'INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY',q['deterministic_holds'])
        self.assertEqual(q['deterministic_holds'],[])
        self.assertEqual({r['status'] for r in q['mandatory_independent_semantic_challenges']},
            {'HOLD_STAGE_CLOCK_MAPPING_UNPROVEN','HOLD_DATED_REACHABILITY_UNPROVEN'})
        self.assertFalse(c['stage_timing']['timing_verified'])
        self.assertFalse(c['dated_availability']['dated_availability_verified'])
        self.assertFalse(c['transaction_role_timing']['cash_reconciliation']['actual_cash_verified'])
        self.assertFalse(q['whole_plan_review_verified'])
        self.assertFalse(q['execution_authorized'])
        self.assertFalse(out['execution_authorized'])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertEqual(out['gb2_integration']['whole_plan_challenge_manifest']['status'],'INDEPENDENT_WHOLE_OBJECTIVE_CHALLENGE_INPUT_ONLY')
    def test_ready_manifest_stale_after_actual_input_reconciliation_changes(self):
        import plan_integration as p
        o,_,q=full_run()
        fp=o['gb2_integration']['whole_plan_challenge_manifest']['fingerprint']
        self.assertTrue(p.whole_plan_challenge_matches_current(fp,o))
        changed,_,stage=full_run('cash')
        self.assertFalse(p.whole_plan_challenge_matches_current(fp,changed))
        self.assertEqual(stage['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertEqual(changed['gb2_integration']['whole_plan_challenge_manifest']['challenge_ready_alternative_indices'],[])
        tampered=copy.deepcopy(o)
        tampered['proposals'][0]['gb2_binding']['whole_plan_review_preparation']['mandatory_independent_semantic_challenges'].clear()
        self.assertFalse(p.whole_plan_challenge_matches_current(fp,tampered))

    def test_actual_negative_and_mapped_discrepancies_still_hold(self):
        for fault,expected in [('dated_short','HOLD_DECLARED_DATED_CONTACT_SHORTFALL'),
            ('availability_line','HOLD_DATED_AVAILABILITY_RECEIPTS_UNRESOLVED'),
            ('missing_role','HOLD_INVALID_TRANSACTION_RECEIPT_MAP'),
            ('late_clearance','HOLD_DECLARED_STAGE_TIMING_DISCREPANCY'),
            ('missing_acceptance','HOLD_UNRESOLVED_STAGE_TAILS'),
            ('cash','HOLD_DECLARED_CASH_DISCREPANCY'),('refund','HOLD_DECLARED_REFUND_RECONCILIATION'),
            ('actual_aggregate_as_lines','HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED')]:
            with self.subTest(fault=fault):
                o,b,q=full_run(fault)
                self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
                self.assertIn(expected,[r['status'] for r in q['deterministic_holds']])
                self.assertFalse(o['execution_authorized'])
                self.assertIsNone(o['gb2_integration']['selected_plan'])

if __name__=='__main__':unittest.main()
