"""Controlled dated-window admission controls; no genuine prospective buyer data."""
from datetime import date,timedelta
import copy, hashlib, json, unittest
from test_acquisition_cohort_bytes import fixture,ACTUAL_AGGREGATE
from test_acquisition_event_lineage import linked,bind,recover,ref,encode
from acquisition_cohort import audit_dated_availability

V3='gb1_acquisition_observation_export_v3'
AV='gb1_acquisition_availability_record_v1'

def date_on(doc,d):
    return (date.fromisoformat(doc['cohort_scope']['objective_scope']['as_of'])+timedelta(days=d)).isoformat()
def dated(f,windows):
    doc,events=linked(f)
    doc['protocol']=V3
    doc['remaining_reachable_ids']=[f'future-{i}' for i in range(len(windows))]
    doc['remaining_availability']=[dict(buyer_id=bid,available_from=date_on(doc,a),available_through=date_on(doc,b),
                                         recorded_on=date_on(doc,0)) for bid,(a,b) in zip(doc['remaining_reachable_ids'],windows)]
    rows=[dict(protocol=AV,cohort_id=doc['cohort_id'],cohort_scope_sha256=hashlib.sha256(json.dumps(doc['cohort_scope'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),**r) for r in doc['remaining_availability']]
    raw=b'\n'.join(encode(r) for r in events+rows)+b'\n'
    src,_=bind(doc,events,raw)
    doc['availability_receipts']=[dict(buyer_id=r['buyer_id'],receipt=src,line_locator=f'lines:{i}-{i}') for i,r in enumerate(rows,len(events)+1)]
    return doc,src,raw

class DatedPool(unittest.TestCase):
    def test_real_aggregate_does_not_create_dated_availability(self):
        f=fixture();doc,src,raw=dated(f,[(0,3)]*8)
        forged=ref(src['id'],ACTUAL_AGGREGATE)
        for r in doc['occurrence_receipts']+doc['availability_receipts']:r['receipt']=forged
        x=recover(f,doc,forged,ACTUAL_AGGREGATE)
        self.assertEqual(x['dated_availability']['lineage']['matched_count'],0)
        self.assertFalse(x['dated_availability']['dated_availability_verified'])
    def test_flexible_count_shortfall_with_enough_ids_and_exact_lines(self):
        for fit in (False,True):
            f=fixture(fit=fit);doc,src,raw=dated(f,[(0,0)]*8)
            x=recover(f,doc,src,raw);d=x['dated_availability']
            self.assertEqual(x['remaining_horizon']['minimum_contact_shortfall'],0)
            self.assertEqual(d['minimum_contact_window']['matched_contacts'],4)
            self.assertEqual(d['minimum_contact_window']['shortfall'],4)
            self.assertEqual(d['status'],'HOLD_DECLARED_DATED_CONTACT_SHORTFALL')
            self.assertEqual(d['lineage']['matched_count'],8)
            self.assertFalse(d['execution_authorized'])
    def test_earliest_expiry_matching_avoids_greedy_false_rejection(self):
        f=fixture();doc,src,raw=dated(f,[(0,1)]*4+[(0,0)]*4)
        d=recover(f,doc,src,raw)['dated_availability']
        self.assertEqual(d['minimum_contact_window']['matched_contacts'],8)
        self.assertEqual(d['status'],'DECLARED_DATED_MATCH_ONLY')
        self.assertFalse(d['dated_availability_verified'])
        self.assertEqual(d['lineage']['matched_count'],8)
    def test_malformed_dates_duplicate_members_and_line_mismatch_hold(self):
        f=fixture()
        for choice in ('duplicate','missing','future_recorded','stale','wrong_span','missing_receipt'):
            doc,src,raw=dated(f,[(0,1)]*8)
            if choice=='duplicate':doc['remaining_availability'][1]['buyer_id']=doc['remaining_availability'][0]['buyer_id']
            if choice=='missing':doc['remaining_availability'].pop()
            if choice=='future_recorded':doc['remaining_availability'][0]['recorded_on']=date_on(doc,1)
            if choice=='stale':doc['remaining_availability'][0]['recorded_on']='2026-11-01'
            if choice=='wrong_span':doc['availability_receipts'][0]['line_locator']=doc['occurrence_receipts'][0]['line_locator']
            if choice=='missing_receipt':doc['availability_receipts'].pop()
            d=recover(f,doc,src,raw)['dated_availability']
            self.assertTrue(d['status'].startswith('HOLD_'),choice)
            self.assertFalse(d['dated_availability_verified'])
    def test_fixed_pilot_and_conditional_scale_do_not_reuse_buyers(self):
        f=fixture();doc,src,raw=dated(f,[(0,0)]*4+[(0,2)]*4)
        sc=doc['cohort_scope'];r=sc['remaining_contact_requirement']
        r.update(minimum_required_contacts_at_assumed_conversion=None,
                 fixed_pilot_contact_schedule=[{'day':0,'contacts':4}],
                 conditional_post_review_contact_schedule=[{'contact_day':2,'contacts':4}])
        # Pure matching test only; changed scope makes original line evidence stale.
        d=audit_dated_availability(doc,sc)
        self.assertEqual(d['fixed_pilot']['matched_contacts'],4)
        self.assertEqual(d['conditional_joined_path']['matched_contacts'],8)
        doc['remaining_availability'][7]['available_through']=date_on(doc,1)
        d=audit_dated_availability(doc,sc)
        self.assertEqual(d['conditional_joined_path']['shortfall'],1)
        self.assertEqual(d['status'],'HOLD_DECLARED_DATED_CONTACT_SHORTFALL')
        self.assertFalse(d['execution_authorized'])

if __name__=='__main__':unittest.main()
