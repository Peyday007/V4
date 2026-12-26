"""Existing protected recovery boundary: controlled observations, real aggregate negative."""
import copy, hashlib, json, os, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import plan_integration as p
import qualification
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke, identity
from test_plan_review_response import synthetic_pass_shape
from test_objective_fit_packet import ObjectiveFitPacket

ACTUAL_AGGREGATE=b'2026-12-26T00:12:56.5261282Z   delivery: 1294 sent, 19 bounced, 13 replied, 448 leads in the campaign (Instantly\'s records)\n'

def fixture(fit=False,*,collection_days=None,delivery_contract=None):
    s,packet,proposal,g=ObjectiveFitPacket().feasible()
    if fit:
        import investigation
        dossier=s['investigations']['dossiers']['freight'][-1];dossier['model']['unit']='USD per completed shipment'
        dossier['challenge_fingerprint']=investigation.decision_fingerprint(dossier['model'],dossier['findings'],dossier['frame'],None)
        packet=qualification.review_packets(s)[0]
        proposal['gb2_binding'].update(packet_fingerprint=packet['fingerprint'],transaction_unit=dossier['model']['unit'])
    scope={'currency':'USD','geography':'Detroit, Michigan','as_of':'2026-12-24'}
    g['objective_scope']=dict(scope,evidence_not_before='2026-12-01')
    proposal.update(local_scope=scope,sales_days=2,contacts_per_day=4,market_sales=4,reply_rate=.5,close_rate=.5)
    if collection_days is not None:proposal['collection_days']=collection_days
    if delivery_contract is not None:proposal['delivery_contract']=delivery_contract
    refs=[packet['fingerprint']+':42']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        target=invoke(s,proposal,g,refs)['proposals'][0]['gb2_binding']['protected_plan_review_request']
    req=target['current_request'];check=next(k for k,v in req['review_response_schema']['checks'].items() if v.get('cohort_term_names'))
    return s,proposal,g,refs,target,check

def event(id,on,recorded=None):return {'id':id,'on':on,'recorded_on':recorded or on}

def export(target,key):
    sc=target['current_request']['review_response_schema']['checks'][key]['cohort_scope']
    rows=[]
    for i in range(4):
        rows.append(dict(buyer_id='buyer-'+str(i),delivery_status='DELIVERED',contact=event(f'contact-{i}','2026-12-02'),
            reply=event(f'reply-{i}','2026-12-03') if i<2 else None,
            paid=event(f'paid-{i}','2026-12-04') if i==0 else None,
            accepted=event(f'accept-{i}','2026-12-05') if i==0 else None,
            cleared=event(f'clear-{i}','2026-12-06') if i==0 else None,refund=None))
    return dict(protocol='gb1_acquisition_observation_export_v1',cohort_scope=copy.deepcopy(sc),
                cohort_id='controlled-campaign',first_contact_on='2026-12-02',last_contact_on='2026-12-02',
                observed_through='2026-12-24',prospects=rows,remaining_reachable_ids=[f'future-{i}' for i in range(4)])

def recover(f,raw,shared=True,additional=()):
    s,proposal,g,refs,t,key=f; req=t['current_request'];body=synthetic_pass_shape(req)
    ref=dict(kind='external_receipt',id='controlled-cohort-export',sha256=hashlib.sha256(raw).hexdigest())
    extras=[dict(kind='external_receipt',id='additional-cohort-'+str(i),sha256=hashlib.sha256(b).hexdigest()) for i,b in enumerate(additional)]
    evidence_refs=[ref,*extras]
    body['checks'][key]['support_evidence'].extend(evidence_refs)
    if shared:
        for term in req['review_response_schema']['checks'][key]['cohort_term_names']:
            body['checks']['local:'+term]['support_evidence'].extend(evidence_refs)
    response=dict(protocol=t['response_protocol'],protected_request_fingerprint=t['fingerprint'],plan_review_response=body)
    auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=auth):
        out=invoke(s,proposal,g,refs,[t['fingerprint']+':43'])
    r=out['gb2_integration']['plan_review_receipts'][0];route=out['proposals'][0]['gb2_binding']['plan_review_resolution']
    result=p.bind_plan_review_receipt_bytes(t,r,route,[dict(id=v['id'],sha256=v['sha256'],data=b) for v,b in zip(evidence_refs,(raw,*additional))])
    assert result['execution_authorized'] is False
    return result['acquisition_cohort_arithmetic']

def audit(f,doc):return recover(f,json.dumps(doc,sort_keys=True).encode())

class AcquisitionCohortBytes(unittest.TestCase):
    def test_exact_observed_aggregate_is_not_a_unique_cohort(self):
        x=recover(fixture(),ACTUAL_AGGREGATE)
        self.assertEqual(x['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertFalse(x['evidence_verified'])
    def test_current_typed_export_recomputes_not_approves(self):
        f=fixture();x=audit(f,export(f[4],f[5]))
        self.assertEqual(x['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
        self.assertEqual(x['counts']['mature_eligible'],4)
        self.assertEqual(x['counts']['timely_replies'],2)
        self.assertEqual(x['counts']['timely_paid'],1)
        self.assertEqual(x['counts']['accepted_cleared_not_refunded'],1)
        self.assertFalse(x['evidence_verified']);self.assertFalse(x['execution_authorized'])
        self.assertFalse(x['forecasts_verified'])
    def test_invalid_rows_duplicate_scope_dates_and_order(self):
        f=fixture();base=export(f[4],f[5]);cases=[]
        q=copy.deepcopy(base);q['prospects'].append(q['prospects'][0].copy());cases.append(q)
        q=copy.deepcopy(base);q['prospects'][1]['reply']['id']=q['prospects'][0]['reply']['id'];cases.append(q)
        q=copy.deepcopy(base);q['cohort_scope']['buyer']='unrelated';cases.append(q)
        q=copy.deepcopy(base);q['prospects'][0]['paid']['recorded_on']='2026-12-25';cases.append(q)
        q=copy.deepcopy(base);q['prospects'][0]['reply']=None;cases.append(q)
        q=copy.deepcopy(base);q['remaining_reachable_ids'].append('buyer-0');cases.append(q)
        q=copy.deepcopy(base);q['prospects'][0]['delivery_status']='BOUNCED';cases.append(q)
        for i,q in enumerate(cases):
            with self.subTest(i=i):self.assertEqual(audit(f,q)['status'],'HOLD_INVALID_MATCHED_COHORT')
    def test_late_and_censored_are_not_timely_conversion(self):
        f=fixture();q=export(f[4],f[5]);q['last_contact_on']='2026-12-24'
        q['prospects'][3]['contact']=event('contact-3','2026-12-24')
        q['prospects'][0]['paid']=event('paid-0','2026-12-05');q['prospects'][0]['accepted']=event('accept-0','2026-12-05')
        x=audit(f,q);self.assertEqual(x['status'],'HOLD_POINT_ASSUMPTION_DISCREPANCY')
        self.assertEqual(x['counts']['censored_eligible'],1);self.assertEqual(x['counts']['late_paid'],1)
        self.assertEqual(x['counts']['timely_paid'],0);self.assertEqual(x['counts']['mature_eligible'],3)
    def test_short_remaining_pool_and_refund_are_visible(self):
        f=fixture();q=export(f[4],f[5]);q['remaining_reachable_ids']=['future-1'];q['prospects'][0]['refund']=event('refund-0','2026-12-07')
        x=audit(f,q);self.assertEqual(x['status'],'HOLD_POINT_ASSUMPTION_DISCREPANCY')
        self.assertIn('market_sales',x['discrepancies']);self.assertEqual(x['counts']['accepted_cleared_not_refunded'],0)
        self.assertEqual(x['counts']['refunded'],1)
    def test_scoped_fit_and_translation_use_identical_calculation(self):
        for fit in (False,True):
            f=fixture(fit=fit);self.assertEqual(f[5],'proof:acquisition' if fit else 'translation:acquisition')
            x=audit(f,export(f[4],f[5]));self.assertEqual(x['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
            self.assertEqual(x['reply_rate']['observed_fraction'],{'numerator':2,'denominator':4})
            self.assertFalse(x['reply_rate']['conditional_reject_null_rate_at_or_below_floor'])
    def test_due_asof_day_is_censored_and_no_early_rejection(self):
        f=fixture();q=export(f[4],f[5]);q['first_contact_on']=q['last_contact_on']='2026-12-22'
        for i,row in enumerate(q['prospects']):
            row.update(contact=event('same-'+str(i),'2026-12-22'),reply=None,paid=None,accepted=None,cleared=None)
        x=audit(f,q);self.assertEqual(x['status'],'HOLD_INSUFFICIENT_OR_CENSORED_COHORT')
        self.assertEqual(x['counts']['mature_eligible'],0);self.assertEqual(x['counts']['censored_eligible'],4)
        self.assertIsNone(x['reply_rate']['observed_fraction'])
    def test_wrong_recording_day_and_duplicate_json_not_promoted(self):
        f=fixture();doc=export(f[4],f[5]);doc['prospects'][0]['paid']['recorded_on']='2026-12-03'
        self.assertEqual(audit(f,doc)['status'],'HOLD_INVALID_MATCHED_COHORT')
        q=json.dumps(export(f[4],f[5]));raw=(q[:-1]+', "cohort_id":"second"}').encode()
        self.assertEqual(recover(f,raw)['status'],'HOLD_INVALID_MATCHED_COHORT')
    def test_invalid_joint_original_does_not_disappear_behind_valid_cohort(self):
        f=fixture(); raw=json.dumps(export(f[4],f[5]),sort_keys=True).encode()
        cases=[b'{"cohort_id":"conflicting",'+raw[1:],
               raw[:-1]+b',"protocol":"unrelated"}']
        for bad in cases:
            with self.subTest(bad=hashlib.sha256(bad).hexdigest()):
                x=recover(f,raw,additional=(bad,))
                self.assertEqual(x['status'],'HOLD_INVALID_MATCHED_COHORT')
                self.assertNotIn('counts',x)
                self.assertFalse(x['execution_authorized'])
                self.assertIn(hashlib.sha256(bad).hexdigest(),x['invalid_typed_receipt_sha256'])
        # A genuine aggregate and an unrelated JSON file are separate evidence,
        # not competing typed exports: do not reject the valid diagnostic.
        x=recover(f,raw,additional=(ACTUAL_AGGREGATE,b'{"protocol":"unrelated","bad":1,"bad":2}'))
        self.assertEqual(x['status'],'POINT_ARITHMETIC_NOT_CONTRADICTED_ONLY')
        self.assertFalse(x['execution_authorized'])
    def test_document_not_shared_by_every_local_claim_holds(self):
        f=fixture();self.assertEqual(recover(f,json.dumps(export(f[4],f[5])).encode(),False)['status'],'HOLD_NO_MATCHED_TYPED_COHORT')

if __name__=='__main__':unittest.main()
