"""Controlled pending review fixtures; no source claims or qualification."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from reviewed_source_priority import fingerprint
import native_pending_review as pending
import native_transport_replay as transport
import native_continuation_overlay as overlay
import native_continuation_runner as advance
import test_native_transport_replay as fixtures

class PendingTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.TransportReplayTests();f.setUp();self.addCleanup(f.doCleanups);self.f=f
        x=f.f;b=copy.deepcopy(f.bundle)
        text='Controlled source-only fixture';sha=hashlib.sha256(text.encode()).hexdigest()
        b['pages']=[{'url':x.url,'kind':'web','text':text,'text_sha256':sha}]
        b['candidate_pages']={x.name:[x.url]}
        b['question_screen_receipts']=[{'candidate':x.name,'url':x.url,'own_question':True,'text_sha256':sha}]
        b['retrieval_errors']=[]
        b['native_direct_transport_outcomes'][0].update(status='READABLE_UNSCOPED_CONTEXT_ONLY',body_sha256=sha)
        self.receipt=transport.export(x.state,x.catalog,b);self.origin=f.origin
        self.base=x.state;self.catalog=x.catalog;self.retained=transport.retain(self.base,self.catalog,self.receipt,self.origin)
        self.hold={'protocol':pending.PROTOCOL,'authority':pending.AUTHORITY,'lane':'frame',
                   'reason':'INDEPENDENT_FRAME_RESPONSE_PENDING','expected_count':1,'step_statuses':['success'],
                   'scope_sha256s':[self.receipt['records'][0]['scope_sha256']],'discovery_task_ids':[],
                   'bundle_fingerprint':self.receipt['bundle_fingerprint'],'origin':self.origin,
                   'request_fingerprint':'c'*64,'request_issued_at':'2026-12-26T05:58:00Z','request_artifact_id':6,
                   'request_artifact_sha256':'d'*64,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
    def test_pending_holds_exact_scope_without_negative_verdict(self):
        self.assertEqual(transport.recent_retry_scopes(self.retained),set())
        out=pending.retain(self.retained,self.receipt,self.origin,[self.hold],source=None,frame=None)
        self.assertEqual(transport.recent_retry_scopes(out),set(self.hold['scope_sha256s']))
        self.assertEqual({k:v for k,v in out.items() if k!=pending.HISTORY},self.retained)
        self.assertEqual(out[pending.HISTORY][fingerprint(self.hold)],self.hold)
        m=overlay.export(self.base,self.catalog,out,origin=self.origin,selection_at='2026-12-26T05:55:00Z')
        self.assertEqual(overlay.restore(self.base,self.catalog,m,expected_sha256=fingerprint(m)),out)

    def test_refuse_changed_scope_request_origin_and_completed_lane(self):
        for change in ('scope','origin','authority','completed','duplicate','wrong_steps','discovery'):
            hold=copy.deepcopy(self.hold);args=dict(source=None,frame=None);holds=[hold]
            if change=='scope':hold['scope_sha256s']=['0'*64]
            if change=='origin':hold['origin']['artifact_id']=9
            if change=='authority':hold['commercial_qualification']=True
            if change=='completed':args['frame']={}
            if change=='duplicate':holds.append(hold)
            if change=='wrong_steps':hold['step_statuses']=['failure']
            if change=='discovery':hold['discovery_task_ids']=['fake']
            with self.subTest(change=change),self.assertRaises(ValueError):pending.retain(self.retained,self.receipt,self.origin,holds,**args)

    def test_full_worker_replays_transport_unresolved_hold_and_overlay(self):
        packet={'source':None,'frame':None,'transport':{'receipt':self.receipt,'origin':self.origin},'pending_reviews':[self.hold]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=[];hashes=[]
            for name,body in [('base',self.base),('catalog',{'sources':self.catalog}),('packet',packet)]:
                raw=json.dumps(body).encode();p=root/(name+'.json');p.write_bytes(raw);paths.append(p);hashes.append(hashlib.sha256(raw).hexdigest())
            out=root/'out';out.mkdir(mode=0o700)
            result=advance.advance(*paths,out,base_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2],
                expected_starting_state=fingerprint(self.base),selection_at='2026-12-26T05:55:00Z',next_selection_at='2026-12-26T06:01:00Z')
            self.assertEqual(result['pending_review_lane_count'],1)
            state=json.loads((out/'ledger.json').read_text());self.assertEqual(transport.recent_retry_scopes(state),set(self.hold['scope_sha256s']))
            self.assertEqual(state.get('claims'),self.base.get('claims'));self.assertFalse(result['commercial_qualification'])

if __name__=='__main__':unittest.main()
