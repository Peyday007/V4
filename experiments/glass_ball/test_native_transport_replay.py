"""Synthetic transport outcomes; no commercial evidence or GitHub authentication."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import ExitStack

import native_transport_replay as t
import native_public_replay_runner as runner
import research_preflight as pre
import runtime
from reviewed_source_priority import fingerprint
from test_native_direct_preflight import NativeDirectPreflightTest

class TransportReplayTests(unittest.TestCase):
    def setUp(self):
        f=NativeDirectPreflightTest();f.setUp();self.f=f
        self.origin={'run_id':'111','run_attempt':'1','producer_sha':'a'*40,
                     'artifact_id':42,'artifact_sha256':'b'*64,'completed_at':'2026-12-26T06:00:00Z'}
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(runtime,'decisive_source_request',return_value=f.request))
        self.stack.enter_context(patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})))
        self.stack.enter_context(patch.object(pre,'prepare_plan',return_value={'native_decisive_source_tasks':[{'task_id':f.task['decision_id'],'status':'RETAINED_DIRECT_TRANSPORT'}]}))
        self.bundle={'native_only':True,'ledger_fingerprint':fingerprint(f.state),'pages':[],
                     'candidate_pages':{},'question_screen_receipts':[],
                     'retrieval_errors':[{'url':f.url,'candidates':[f.name],'error':'fixture failure'}],
                     'native_direct_transport_outcomes':[{'task_id':f.task['decision_id'],'candidate':f.name,
                         'lead_id':f.key,'request_fingerprint':fingerprint(f.request),'url':f.url,'source_kind':'web',
                         'status':'RETRYABLE_TRANSPORT_ERROR','body_sha256':None,'authority':t.ROW_AUTHORITY}]}

    def test_exact_failure_records_unknown_and_retry_does_not_change_ledger_facts(self):
        f=self.f;before=copy.deepcopy(f.state);receipt=t.export(f.state,f.catalog,self.bundle)
        out=t.retain(f.state,f.catalog,receipt,self.origin)
        self.assertEqual(f.state,before)
        self.assertEqual({k:v for k,v in out.items() if k!=t.HISTORY},before)
        self.assertEqual(len(out[t.HISTORY]),1)
        self.assertEqual(t.recent_retry_scopes(out),{receipt['records'][0]['scope_sha256']})
        self.assertNotIn(f.url,json.dumps(receipt));self.assertNotIn('fixture failure',json.dumps(receipt))
        self.assertEqual(receipt['paid_ready'],0);self.assertFalse(receipt['commercial_qualification'])

    def test_one_round_deferral_exact_scope_and_retry_fallback(self):
        import research_policy as policy
        f=self.f
        f.task['decision_id']=policy.action_id(f.task)
        self.bundle['native_direct_transport_outcomes'][0]['task_id']=f.task['decision_id']
        # Rebind selected fixture ID; use actual policy ID as runtime does.
        with patch.object(pre,'prepare_plan',return_value={'native_decisive_source_tasks':[
                {'task_id':f.task['decision_id'],'status':'RETAINED_DIRECT_TRANSPORT'}]}):
            receipt=t.export(f.state,f.catalog,self.bundle)
            out=t.retain(f.state,f.catalog,receipt,self.origin)
        action=dict(f.task,anchored=True,missing_count=1)
        alternative=dict(action,model='fixture-other',root='https://example.org/alternative',missing_count=5)
        deferred=t.deferred_action_ids(out,[action,alternative],f.catalog)
        self.assertEqual(deferred,{f.task['decision_id']})
        chosen,ranked=policy.select([action,alternative],[],1,defer_ids=deferred)
        self.assertEqual(chosen[0]['model'],'fixture-other')
        self.assertEqual(len(ranked),2)
        chosen,_=policy.select([action],[],1,defer_ids=deferred)
        self.assertEqual(chosen[0]['model'],f.name) # no starvation or idle
        out['public_discovery_leads'][f.key]['title']='New provider metadata'
        self.assertEqual(t.deferred_action_ids(out,[action,alternative],f.catalog),set())

    def test_changed_status_missing_or_duplicate_outcome_rejected(self):
        for mutate in ('status','request_fingerprint','url','missing','duplicate','body'):
            b=copy.deepcopy(self.bundle);row=b['native_direct_transport_outcomes'][0]
            if mutate=='status':row['status']='NO_READABLE_PACKET_HOLD'
            elif mutate=='request_fingerprint':row['request_fingerprint']='0'*64
            elif mutate=='url':row['url']='https://example.net/'
            elif mutate=='missing':b['native_direct_transport_outcomes']=[]
            elif mutate=='duplicate':b['native_direct_transport_outcomes'].append(row)
            else:row['body_sha256']='0'*64
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):
                t.export(self.f.state,self.f.catalog,b)

    def test_readable_unscoped_body_remains_transport_not_review(self):
        f=self.f;b=copy.deepcopy(self.bundle);text='Controlled source body only'
        digest=hashlib.sha256(text.encode()).hexdigest()
        b['pages']=[{'url':f.url,'kind':'web','text':text,'text_sha256':digest}]
        b['candidate_pages']={f.name:[f.url]}
        b['question_screen_receipts']=[{'candidate':f.name,'url':f.url,'own_question':True,'text_sha256':digest}]
        b['retrieval_errors']=[]
        b['native_direct_transport_outcomes'][0].update(status='READABLE_UNSCOPED_CONTEXT_ONLY',body_sha256=digest)
        receipt=t.export(f.state,f.catalog,b)
        out=t.retain(f.state,f.catalog,receipt,self.origin)
        self.assertEqual(t.recent_retry_scopes(out),set())
        self.assertNotIn(text,json.dumps(out[t.HISTORY]))
        self.assertEqual(receipt['records'][0]['status'],'READABLE_UNSCOPED_CONTEXT_ONLY')
        b['pages'][0]['text']+='tamper'
        with self.assertRaises(ValueError):t.export(f.state,f.catalog,b)

    def test_protected_transport_only_replay_without_source_or_frame(self):
        f=self.f;receipt=t.export(f.state,f.catalog,self.bundle)
        packet={'source':None,'frame':None,'transport':{'receipt':receipt,'origin':self.origin}}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=[root/(n+'.json') for n in ('ledger','catalog','packet')]
            hashes=[]
            for path,value in zip(paths,(f.state,{'sources':f.catalog},packet)):
                raw=json.dumps(value).encode();path.write_bytes(raw);hashes.append(hashlib.sha256(raw).hexdigest())
            result=runner.apply(*paths,root/'updated.json',ledger_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2])
            self.assertEqual(result['transport_records'],1)
            self.assertEqual(result['source_records'],0);self.assertEqual(result['frame_records'],0)
            self.assertEqual(result['paid_ready'],0)
            self.assertEqual(t.recent_retry_scopes(json.loads((root/'updated.json').read_bytes())),{receipt['records'][0]['scope_sha256']})
            self.assertEqual((root/'updated.json').stat().st_mode&0o077,0)

    def test_tampered_receipt_or_exact_scope_refused(self):
        f=self.f;receipt=t.export(f.state,f.catalog,self.bundle)
        for field,value in [('scope_sha256','c'*64),('task_id','other'),('body_sha256','0'*64)]:
            changed=copy.deepcopy(receipt);changed['records'][0][field]=value
            with self.assertRaises(ValueError):t.retain(f.state,f.catalog,changed,self.origin)
        changed=copy.deepcopy(f.state);changed['public_discovery_leads'][f.key]['title']='Changed metadata'
        with self.assertRaises(ValueError):t.retain(changed,f.catalog,receipt,self.origin)

    def test_positive_work_manifest_preserves_unresolved_without_quote(self):
        q={'question_id':'1'*64,'source_sha256':'2'*64,'quote_sha256':hashlib.sha256(b'Controlled quote').hexdigest(),'quote':'Controlled quote'}
        work={'protocol':'gb2_native_original_positive_free_work_v1','commercial_qualification':False,
              'rental_authorized':False,'paid_ready':0,'source_request_fingerprint':'4'*64,
              'source_response_fingerprint':'5'*64,'tasks':[{'source':q,'next_action':'CHECK',
                'scope_sha256':'6'*64,'native_task_id':'fixture-task'}],'unrouted':[
                    {'source':dict(q,question_id='7'*64),'next_action':'RESOLVE_SCOPE'}]}
        work['work_fingerprint']=fingerprint(work)
        out=t.retain_pending_work(self.f.state,work,self.origin)
        self.assertEqual(len(out[t.PENDING]),2)
        self.assertEqual({r['disposition'] for r in out[t.PENDING].values()},{'PENDING_EXACT_FREE_WORK','HOLD_EXACT_SCOPE'})
        self.assertNotIn('Controlled quote',json.dumps(out))
        self.assertEqual({k:v for k,v in out.items() if k!=t.PENDING},self.f.state)
        self.assertEqual(t.retain_pending_work(out,work,self.origin),out)

if __name__=='__main__':unittest.main()
