"""Controlled exact-source joins plus actual historical aggregate negative."""
import copy, hashlib, json, sys, unittest
from types import SimpleNamespace
from unittest.mock import patch
import plan_integration as p
import qualification
from test_acquisition_cohort_bytes import ACTUAL_AGGREGATE, fixture, export, audit
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke, identity
from test_plan_review_response import synthetic_pass_shape

V2='gb1_acquisition_observation_export_v2'
RECORD='gb1_acquisition_occurrence_record_v1'

def encode(value):return json.dumps(value,sort_keys=True,ensure_ascii=False).encode()
def ref(id,raw):return dict(kind='external_receipt',id=id,sha256=hashlib.sha256(raw).hexdigest())

def linked(f):
    doc=export(f[4],f[5]);doc['protocol']=V2;rows=[]
    for r in doc['prospects']:
        for stage in ('contact','reply','paid','accepted','cleared','refund'):
            e=r[stage]
            if e is None:continue
            rows.append(dict(protocol=RECORD,cohort_id=doc['cohort_id'],
                cohort_scope_sha256=p.fingerprint(doc['cohort_scope']),buyer_id=r['buyer_id'],
                delivery_status=r['delivery_status'] if stage=='contact' else None,
                stage=stage,event_id=e['id'],on=e['on'],recorded_on=e['recorded_on']))
    return doc,rows

def bind(doc,rows,raw=None):
    raw=raw if raw is not None else b'\n'.join(encode(r) for r in rows)+b'\n'
    src=ref('controlled-occurrence-source',raw)
    doc['occurrence_receipts']=[dict(event_id=r['event_id'],receipt=src,line_locator=f'lines:{i}-{i}')
                               for i,r in enumerate(rows,1)]
    return src,raw

def recover(f,doc,source=None,raw=None,*,cite=True):
    s,proposal,g,refs,t,key=f;req=t['current_request'];body=synthetic_pass_shape(req)
    data=encode(doc);exp=ref('controlled-cohort-export',data)
    for k in [key]+['local:'+v for v in req['review_response_schema']['checks'][key]['cohort_term_names']]:
        body['checks'][k]['support_evidence'].append(exp)
    if source is not None and cite:body['checks'][key]['support_evidence'].append(source)
    response=dict(protocol=t['response_protocol'],protected_request_fingerprint=t['fingerprint'],plan_review_response=body)
    auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
        out=invoke(s,proposal,g,refs,[t['fingerprint']+':43'])
    r=out['gb2_integration']['plan_review_receipts'][0];route=out['proposals'][0]['gb2_binding']['plan_review_resolution']
    recovered=[dict(id=exp['id'],sha256=exp['sha256'],data=data)]
    if source is not None and raw is not None and cite:recovered.append(dict(id=source['id'],sha256=source['sha256'],data=raw))
    result=p.bind_plan_review_receipt_bytes(t,r,route,recovered)
    assert result['execution_authorized'] is False
    return result['acquisition_cohort_arithmetic']

class EventLineage(unittest.TestCase):
    def test_historical_count_export_explicitly_holds_without_event_lineage(self):
        f=fixture();x=audit(f,export(f[4],f[5]))
        self.assertEqual(x['occurrence_lineage']['status'],'HOLD_NO_OCCURRENCE_RECEIPT_DECLARATIONS')
        self.assertFalse(x['occurrence_lineage']['independent_lineage_verified'])

    def test_exact_typed_lines_reconcile_all_events_not_authentication(self):
        for fit in (False,True):
            f=fixture(fit=fit);doc,rows=linked(f);src,raw=bind(doc,rows)
            x=recover(f,doc,src,raw);self.assertEqual(x['counts']['timely_paid'],1)
            line=x['occurrence_lineage']
            self.assertEqual(line['status'],'ALL_DECLARED_OCCURRENCE_LINES_MATCH_ONLY')
            self.assertEqual(line['matched_count'],len(rows));self.assertEqual(line['required_count'],len(rows))
            self.assertFalse(line['independent_lineage_verified']);self.assertFalse(line['execution_authorized'])

    def test_missing_uncited_and_aggregate_sources_never_satisfy(self):
        f=fixture();doc,rows=linked(f);src,raw=bind(doc,rows)
        for value in (recover(f,doc,src,None),recover(f,doc,src,raw,cite=False)):
            self.assertEqual(value['occurrence_lineage']['status'],'HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED')
            self.assertEqual(value['occurrence_lineage']['matched_count'],0)
        src,raw=bind(doc,rows,ACTUAL_AGGREGATE)
        x=recover(f,doc,src,raw)
        self.assertEqual(x['occurrence_lineage']['status'],'HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED')
        self.assertEqual(x['occurrence_lineage']['matched_count'],0)

    def test_changed_scope_stage_buyer_dates_and_misattribution(self):
        f=fixture()
        for key,value in (('event_id','another-event'),('stage','paid'),('buyer_id','different-buyer'),
                          ('on','2026-12-03'),('recorded_on','2026-12-08'),('cohort_scope_sha256','a'*64),
                          ('delivery_status','BOUNCED')):
            doc,rows=linked(f);expected_ids=[r['event_id'] for r in rows]
            src,raw=bind(doc,rows);rows[0][key]=value
            raw=b'\n'.join(encode(r) for r in rows)+b'\n';src=ref('controlled-occurrence-source',raw)
            for d,event_id in zip(doc['occurrence_receipts'],expected_ids):d.update(receipt=src,event_id=event_id)
            x=recover(f,doc,src,raw)
            self.assertEqual(x['occurrence_lineage']['status'],'HOLD_OCCURRENCE_RECEIPTS_UNRESOLVED')
            self.assertEqual(x['occurrence_lineage']['matched_count'],len(rows)-1)

    def test_incomplete_duplicate_or_reused_physical_line_rejected(self):
        f=fixture()
        for change in ('missing','duplicate','same_span','multiline','foreign'):
            doc,rows=linked(f);src,raw=bind(doc,rows)
            if change=='missing':doc['occurrence_receipts'].pop()
            if change=='duplicate':doc['occurrence_receipts'].append(copy.deepcopy(doc['occurrence_receipts'][0]))
            if change=='same_span':doc['occurrence_receipts'][1]['line_locator']='lines:1-1'
            if change=='multiline':doc['occurrence_receipts'][0]['line_locator']='lines:1-2'
            if change=='foreign':doc['occurrence_receipts'][0]['event_id']='foreign-event'
            x=recover(f,doc,src,raw)
            self.assertEqual(x['occurrence_lineage']['status'],'HOLD_INVALID_OCCURRENCE_RECEIPT_MAP')

if __name__=='__main__':unittest.main()
