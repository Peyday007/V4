"""Controlled exact-original acquisition-role clocks; real aggregate negative."""
import json
import unittest
from unittest.mock import patch

import qualification
from planning import DELIVERY_SCOPE, CONTACT_COST_SCOPE
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke
from test_fit_admission_prerequisites import scoped_fit
from test_fixed_pilot_design import design
from test_whole_plan_ready import complete_inputs
from test_whole_plan_recovery import case, projection
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, checked, diagnostic_only, bind_roles
from test_acquisition_role_cash import batch
from test_acquisition_event_lineage import encode


def scoped_complete_fixture():
    s,p,g,_=scoped_fit()
    p.update(sales_days=1,collection_days=2,delivery_contract={
        'scope':DELIVERY_SCOPE,'acceptance_lag_days':1,
        'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':1},
        acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=0,
        pilot_design_contract=design(sample_size=2,contact_schedule=[{'day':0,'contacts':2}],
            observation_cutoff_day=4,review_day=5,max_committed_expense=1240,
            minimum_paid_delivered_cleared=2,conversion_floor='0.2',design_alternative_rate='0.95'))
    packet=qualification.review_packets(s)[0];refs=[packet['fingerprint']+':42']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        t=invoke(s,p,g,refs)['proposals'][0]['gb2_binding']['protected_plan_review_request']
    assert t['review_purpose']=='WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY'
    key=next(k for k,v in t['current_request']['review_response_schema']['checks'].items() if v.get('cohort_term_names'))
    return s,p,g,refs,t,key


def inputs(early):
    with patch('test_whole_plan_ready.complete_fixture',scoped_complete_fixture):
        f,doc,_,original=complete_inputs()
    # The actual contact date remains day 2. Reply and paid order arrive
    # day 3, within the one-day modeled acquisition window. All delivery
    # and cash clocks remain in bound even if the booking is shifted earlier.
    changes={}
    for buyer in doc['prospects']:
        for stage in ('reply','paid','accepted','cleared'):
            e=buyer[stage]
            if e:
                d='2026-12-04' if stage=='cleared' else '2026-12-03'
                e.update(on=d,recorded_on=d);changes[e['id']]=d
    for e in doc['transaction_events']:
        d=changes.get(e['event_id'],'2026-12-03')
        if early and e['event_id']=='book-0':d='2026-12-02'
        e.update(on=d,recorded_on=d)
    raw=original.splitlines()[:-len(doc['transaction_events'])]
    for i,line in enumerate(raw):
        record=json.loads(line)
        if record.get('event_id') in changes:
            d=changes[record['event_id']]
            record.update(on=d,recorded_on=d);raw[i]=encode(record)
    src,raw=bind_roles(doc,b'\n'.join(raw)+b'\n')
    return f,doc,src,raw


class BookingAcquisitionClock(unittest.TestCase):
    def test_booking_before_linked_reply_blocks_whole_objective_challenge(self):
        from plan_integration import whole_plan_challenge_matches_current
        old_fingerprint=None
        for early in (False,True):
            with self.subTest(early=early):
                f,doc,src,raw=inputs(early)
                run,manifest=case(f,encode(doc),(src,raw),all_receipts=True)
                out=run(manifest,whole_request=True,whole_task=True)
                current=out['current_result'];b,q=projection(current)
                cohort=b['acquisition_cohort_arithmetic']
                tx=cohort['transaction_role_timing']
                self.assertEqual(b['matched_count'],b['required_count'])
                self.assertEqual(tx['lineage']['matched_count'],10)
                self.assertEqual(cohort['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
                self.assertEqual(tx['cash_reconciliation']['status'],'DECLARED_GROSS_ROLE_COMPARISON_ONLY')
                self.assertFalse(out['execution_authorized'])
                if early:
                    self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
                    self.assertIn('CHRONOLOGY:REPLY>BOOKING',tx['role_discrepancies'])
                    self.assertFalse(whole_plan_challenge_matches_current(old_fingerprint,current))
                    self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
                    self.assertIsNone(out['whole_review_request']);self.assertIsNone(out['whole_review_task'])
                else:
                    self.assertEqual(tx['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
                    self.assertEqual(q['status'],'INDEPENDENT_WHOLE_PLAN_CHALLENGE_INPUT_ONLY')
                    self.assertIsNotNone(out['whole_review_request']);self.assertIsNotNone(out['whole_review_task'])
                    old_fingerprint=current['gb2_integration']['whole_plan_challenge_manifest']['fingerprint']
                    self.assertTrue(whole_plan_challenge_matches_current(old_fingerprint,current))

    def test_batch_and_initial_recurring_missing_booking_not_a_complete_clock(self):
        f=fixture(collection_days=5)
        for mode in ('joint_batch','recurring_initial_cohort'):
            doc,raw=batch(f) if mode=='joint_batch' else controlled(f)
            if mode=='recurring_initial_cohort':
                scope=doc['cohort_scope'];scope['model_mode']=mode
                scope['stage_timing_terms']['recurring_contract.periods']=[dict(id='initial',acceptance_lag_days=3)]
                for e in doc['transaction_events']:e['period_id']='initial'
            with self.subTest(mode=mode):
                self.assertEqual(diagnostic_only(doc,raw)['status'],'DECLARED_ROLE_CLOCK_COMPARISON_ONLY')
                doc['transaction_events']=[e for e in doc['transaction_events'] if e['role']!='BOOKING']
                tx=diagnostic_only(doc,raw)
                self.assertEqual(tx['status'],'HOLD_TRANSACTION_ROLE_OR_STAGE_UNRESOLVED')
                self.assertTrue(any(c.get('stage')=='BOOKING' for c in tx['unresolved_clocks']))
                self.assertFalse(tx['execution_authorized'])

    def test_booking_beyond_contact_window_has_its_own_discrepancy(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        changes={'book-0':'2026-12-05','paid-0':'2026-12-05',
                 'commit-0':'2026-12-05','accept-0':'2026-12-06','clear-0':'2026-12-07'}
        for e in doc['transaction_events']:
            d=changes[e['event_id']];e.update(on=d,recorded_on=d)
        for stage in ('paid','accepted','cleared'):
            e=doc['prospects'][0][stage];d=changes[e['id']];e.update(on=d,recorded_on=d)
        lines=raw.splitlines()
        for i,line in enumerate(lines):
            r=json.loads(line)
            if r.get('event_id') in changes:
                d=changes[r['event_id']];r.update(on=d,recorded_on=d);lines[i]=encode(r)
        tx=checked(f,doc,b'\n'.join(lines)+b'\n')
        self.assertEqual(tx['status'],'HOLD_DECLARED_ROLE_CLOCK_DISCREPANCY')
        self.assertFalse(any(x['discrepancy'] for x in tx['clock_checks']))
        self.assertEqual([(x['bound_days'],x['observed_days'],x['discrepancy'])
                          for x in tx['acquisition_clock_checks']],[(2,3,True)])
        self.assertFalse(tx['execution_authorized'])

    def test_real_aggregate_remains_unresolved_not_a_booking(self):
        f=fixture(collection_days=5);doc,raw=controlled(f)
        tx=checked(f,doc,raw,wrong_raw=ACTUAL_AGGREGATE)
        self.assertEqual(tx['status'],'HOLD_TRANSACTION_RECEIPTS_UNRESOLVED')
        self.assertFalse(tx['execution_authorized'])

if __name__=='__main__':unittest.main()
