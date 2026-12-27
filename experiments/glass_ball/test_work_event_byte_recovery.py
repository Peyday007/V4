"""Exact local bytes are not actual receipt semantics or authorized review."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import runtime
from test_work_event_receipts import scoped_case,get,rows_for
from test_work_evidence_contract import CID
from brain_handoff import prepare

PROTOCOL='gb1_held_work_receipt_recovery_v1'

def case(data=None):
    s,_,p,g=scoped_case();m=get(s,p,g)
    raw=data if data is not None else b'controlled receipt not evidence\n'*len(m['requirements'])
    claim=rows_for(m,digest=hashlib.sha256(raw).hexdigest())
    p['gb2_binding']['work_event_receipt_claims']=claim
    doc={'id':'controlled-document','sha256':hashlib.sha256(raw).hexdigest(),'data_base64':base64.b64encode(raw).decode()}
    return s,p,g,claim,doc

def manifest(claim,docs):
    from plan_integration import fingerprint
    return {'protocol':PROTOCOL,'routes':[{'work_event_contract_fingerprint':claim['contract_fingerprint'],
        'submitted_claims_sha256':fingerprint(claim),'receipts':docs}]}

def run(s,p,g,manifest_data=None,*,raw_manifest=None,protected_recovery=False):
    with TemporaryDirectory() as tmp:
        root=Path(tmp);(root/'goal').write_text(json.dumps(g))
        (root/'proposals').write_text(json.dumps(p if isinstance(p,list) else [p]))
        if isinstance(s,Path):state=s
        else:state=root/'ledger';state.write_text(json.dumps(s))
        recovery=None
        if manifest_data is not None or raw_manifest is not None:
            recovery=root/'recovery';recovery.write_text(json.dumps(manifest_data) if raw_manifest is None else raw_manifest)
        old_recovery=None
        if protected_recovery:
            from plan_integration import RECOVERY_PROTOCOL
            old_recovery=root/'protected';old_recovery.write_text(json.dumps({'protocol':RECOVERY_PROTOCOL,'routes':[]}))
        with patch('runtime.ask',side_effect=AssertionError('no model or paid call')):
            r=runtime.gb1(SimpleNamespace(goal=str(root/'goal'),state=str(state),proposals=str(root/'proposals'),
                 gb1_work_receipt_recovery=str(recovery) if recovery else None,
                 gb1_receipt_recovery=str(old_recovery) if old_recovery else None))
        assert not r['execution_authorized'] and r['gb2_integration']['selected_plan'] is None
        assert not r['gb2_integration']['authenticated_qualified_count']
        return r

def binding(r,index=0):
    x=r['proposals'][index]['gb2_binding']
    assert not any(k in x for k in ('objective_fit_review_request','source_to_local_translation_request','protected_plan_review_request'))
    b=x['work_at_risk_hold']['work_event_receipt_byte_binding']
    assert not any(b[k] for k in ('evidence_verified','receipt_authenticated','semantic_scope_verified','independent_lineage_verified','execution_authorized'))
    return b

class WorkReceiptRecovery(unittest.TestCase):
    def test_current_recovery_spans_only_and_missing(self):
        s,p,g,c,doc=case()
        self.assertEqual(binding(run(s,p,g))['status'],'HOLD_MISSING_OR_INVALID_EVENT_RECEIPT_BYTES')
        r=run(s,p,g,manifest(c,[doc]));b=binding(r)
        self.assertEqual(b['status'],'ALL_CLAIMED_EVENT_BYTES_AND_SPANS_MATCH_ONLY')
        self.assertEqual(b['matched_count'],1)
        self.assertEqual(len(b['receipts'][0]['claim_spans']),len(c['rows']))
        self.assertTrue(all(x['status']=='SPAN_MATCH_ONLY' for x in b['receipts'][0]['claim_spans']))
        self.assertNotIn(doc['data_base64'],json.dumps(r))
        self.assertFalse(b['actual_observations'])

    def test_exact_bytes_nontext_out_of_range_corrupt_and_missing(self):
        for data in (b'only one line\n',b'\xff\n'*100):
            s,p,g,c,doc=case(data)
            b=binding(run(s,p,g,manifest(c,[doc])))
            self.assertEqual(b['status'],'HOLD_MISSING_OR_INVALID_EVENT_RECEIPT_BYTES')
            self.assertEqual(b['receipts'][0]['status'],'CLAIM_SPAN_UNRESOLVED')
            self.assertTrue(b['receipts'][0]['exact_bytes_match'])
        s,p,g,c,doc=case()
        b=binding(run(s,p,g,manifest(c,[dict(doc,data_base64=base64.b64encode(b'wrong bytes').decode())])))
        self.assertEqual(b['receipts'][0]['status'],'RECEIPT_DIGEST_MISMATCH')
        self.assertEqual(binding(run(s,p,g,manifest(c,[])))['missing_count'],1)

    def test_set_refuses_wrong_stale_duplicate_addresses_and_malformed_json(self):
        s,p,g,c,doc=case();m=manifest(c,[doc])
        for mutation in ('old_contract','old_claims','unknown_doc','dup_doc','bad_encoding','duplicate_route','missing_route'):
            q=copy.deepcopy(m);route=q['routes'][0]
            if mutation=='old_contract':route['work_event_contract_fingerprint']='0'*64
            elif mutation=='old_claims':route['submitted_claims_sha256']='0'*64
            elif mutation=='unknown_doc':route['receipts'][0]['id']='other'
            elif mutation=='dup_doc':route['receipts'].append(dict(doc))
            elif mutation=='bad_encoding':route['receipts'][0]['data_base64']='?'
            elif mutation=='duplicate_route':q['routes'].append(copy.deepcopy(route))
            else:q['routes']=[]
            with self.subTest(mutation=mutation):
                r=run(s,p,g,q);self.assertEqual(r['gb2_integration']['work_event_receipt_recovery_set']['status'],'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET')
                self.assertEqual(binding(r)['status'],'HOLD_MISSING_OR_INVALID_EVENT_RECEIPT_BYTES')
        r=run(s,p,g,raw_manifest='{"protocol":"test","protocol":"other","routes":[]}')
        self.assertEqual(r['gb2_integration']['work_event_receipt_recovery_set']['status'],'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET')
        # No ambiguous duplicate current path or stale objective/changed claim set.
        for proposals,goal in (([p,p],g),(p,dict(g,target=2501))):
            r=run(s,proposals,goal,m);self.assertEqual(r['gb2_integration']['work_event_receipt_recovery_set']['status'],'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET')

    def test_all_received_partial_claims_still_incomplete(self):
        s,p,g,c,doc=case();c['rows']=[r for r in c['rows'] if r['requirement_id']!='event:7:PROCESSOR_FEE']
        b=binding(run(s,p,g,manifest(c,[doc])))
        self.assertEqual(b['status'],'HOLD_INCOMPLETE_EVENT_CLAIMS_BYTES_MATCH_ONLY')
        self.assertIn('event:7:PROCESSOR_FEE',b['unresolved_requirements'])

    def test_whole_objective_snapshot_includes_current_work_recovery(self):
        from plan_integration import whole_plan_challenge_matches_inputs
        s,p,g,c,doc=case();m=manifest(c,[doc])
        a=run(s,p,g,m,protected_recovery=True)
        before=a['gb2_integration']['whole_plan_challenge_manifest']['fingerprint']
        self.assertTrue(whole_plan_challenge_matches_inputs(before,g,[p],a))
        b=run(s,p,g,manifest(c,[]),protected_recovery=True)
        self.assertNotEqual(before,b['gb2_integration']['whole_plan_challenge_manifest']['fingerprint'])
        self.assertFalse(whole_plan_challenge_matches_inputs(before,g,[p],b))

    def test_tampered_output_cannot_be_recovered(self):
        from work_event_receipts import bind_claim_bytes
        s,p,g,c,doc=case();r=run(s,p,g)
        result=r['proposals'][0]['gb2_binding']['work_at_risk_hold']['work_evidence_contract']
        contract=result['work_event_receipt_contract'];claims=result['work_event_receipt_claim_audit']
        docs=[dict(id=doc['id'],sha256=doc['sha256'],data=base64.b64decode(doc['data_base64']))]
        for k in ('manifest','claim_audit','input_claim'):
            a,b,i=copy.deepcopy((contract,claims,c))
            if k=='manifest':a['requirements'][0]['event_scope']['day']=1
            elif k=='claim_audit':b['claimed_rows'][0]['receipt']['id']='invented'
            else:i['origin_date']='2026-12-02'
            self.assertEqual(bind_claim_bytes(a,i,b,docs)['status'],'HOLD_INVALID_CURRENT_WORK_EVENT_BINDING')

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_real_negative_ledger_and_known_retained_excerpt_never_recover(self):
        f=Path(os.environ['GOAL2_REAL_LEDGER']);original=json.loads(f.read_text())
        s,p,g,c,doc=case()
        r=run(f,p,g,manifest(c,[doc]))
        self.assertEqual(r['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertEqual(r['gb2_integration']['work_event_receipt_recovery_set']['status'],'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET')
        claim=original['claims'][CID];s['claims']={CID:claim};s['cycles']=[next(x for x in original['cycles'] if x.get('id')==claim['cycle'])]
        body,a=prepare(s,CID);p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['source_sha256']=a['sha256']
        p['gb2_binding'].pop('work_event_receipt_claims')
        m=get(s,p,g);c=rows_for(m,digest=a['sha256']);p['gb2_binding']['work_event_receipt_claims']=c
        doc={'id':'controlled-document','sha256':a['sha256'],'data_base64':base64.b64encode(body.encode()).decode()}
        r=run(s,p,g,manifest(c,[doc]))
        self.assertEqual(r['gb2_integration']['work_event_receipt_recovery_set']['status'],'HOLD_INVALID_WORK_EVENT_RECEIPT_RECOVERY_SET')
        hold=r['proposals'][0]['gb2_binding']['work_at_risk_hold']
        self.assertNotIn('work_event_receipt_byte_binding',hold)
        self.assertEqual(hold['work_evidence_contract']['work_event_receipt_claim_audit']['status'],'INVALID_EVENT_RECEIPT_CLAIMS')
if __name__=='__main__':unittest.main()
