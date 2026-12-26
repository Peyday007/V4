"""Synthetic exact source fixture. No live research/reviewer authority."""
import base64
import copy
import hashlib
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch

import native_frame_packet as packet
import native_frame_replay as replay
import native_direct_preflight as direct
import runtime
from exclusive_task_preflight import _window
from reviewed_source_priority import fingerprint
from test_native_direct_preflight import NativeDirectPreflightTest

class NativeFrameReplayTests(unittest.TestCase):
    def setUp(self):
        f=NativeDirectPreflightTest();f.setUp();self.f=f
        self.now=datetime.now(timezone.utc).replace(microsecond=0)
        self.stamp=self.now.strftime('%Y-%m-%dT%H:%M:%SZ')
        self.origin={'run_id':'1','run_attempt':'1','producer_sha':'a'*40,
                     'review_comment_id':42,'reviewer_id':364682195,'review_issue':1781,'artifact_id':5}
        self.quote='synthetic operator provides one delivery service to hypothetical customers'
        sha=hashlib.sha256(self.quote.encode()).hexdigest()
        source={'url':f.url,'kind':'web','body_sha256':sha}
        t={'id':'b'*64,'task_id':f.task['decision_id'],'candidate':f.name,
           'question':f.question,'request_fingerprint':fingerprint(f.request),
           'sources':[dict(source,quote_window_index=base64.b64encode(_window(self.quote,sha)).decode())]}
        self.req={'protocol':packet.PUBLIC_REQUEST,'authority':packet.PUBLIC_AUTHORITY,
                  'ledger_fingerprint':fingerprint(f.state),'catalog_fingerprint':fingerprint(f.catalog),
                  'bundle_fingerprint':'c'*64,'private_request_fingerprint':'d'*64,'tasks':[t],
                  'context':{'GITHUB_RUN_ID':'1','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'a'*40},
                  'issued_at':self.stamp,'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.response={'protocol':packet.RESPONSE,'request_fingerprint':'d'*64,'decisions':[{
            'id':t['id'],'decision':'HYPOTHESIS',
            'frame':{'business':'Fixture operator','customer':'Fixture buyer','job':'Fixture unit','biggest_doubt':'Unverified matched price and cost'},
            'quotes':[{'field':field,'url':f.url,'body_sha256':sha,'quote':self.quote} for field in ('business','customer','job')],
            'reason':'Fixture only; no commercial claims.'}]}
        self.row=f.state['public_discovery_leads'][f.key]['row']

    def retain(self,req=None,response=None,origin=None):
        f=self.f
        with patch.object(runtime,'mechanism_frontier',return_value=([],{'selected':[f.task]})),patch.object(runtime,'decisive_source_request',return_value=f.request):
            return replay.retain(f.state,f.catalog,req or self.req,response or self.response,origin or self.origin,self.stamp)

    def test_retains_only_unverified_frame_and_pin(self):
        before=copy.deepcopy(self.f.state)
        out,ids=self.retain()
        self.assertEqual(len(ids),1)
        self.assertEqual(self.f.state,before)
        self.assertEqual({k:v for k,v in out.items() if k!='native_source_receipt_history'},before)
        receipt=out['native_source_receipt_history'][ids[0]]
        self.assertEqual(receipt['private_request_sha256'],self.req['private_request_fingerprint'])
        self.assertEqual(receipt['public_request_sha256'],fingerprint(self.req))
        self.assertIs(receipt['commercial_qualification'],False)
        self.assertIs(receipt['rental_authorized'],False)
        self.assertEqual(receipt['paid_ready'],0)
        self.assertEqual(replay.resolve(out,self.row,as_of=self.now)['receipt_id'],ids[0])
        with patch.object(runtime,'decisive_source_request',return_value=self.f.request):
            resolved=direct.retained_direct_task(out,self.f.task,self.f.catalog,constraint_context=True)
            self.assertEqual(resolved['working_frame_receipt_id'],ids[0])
            self.assertEqual(resolved['query']['decision_target'],'dimension_unit_margin')
            self.assertIsNone(direct.retained_direct_task(out,self.f.task,self.f.catalog)['frame'])

    def test_tampered_or_expired_scope_refuses(self):
        out,ids=self.retain();receipt=out['native_source_receipt_history'][ids[0]]
        self.assertIsNone(replay.resolve(out,self.row,as_of=self.now+timedelta(days=7)))
        changed=copy.deepcopy(out);changed['investigations']['candidates'][self.f.name]['origin']='different'
        self.assertIsNone(replay.resolve(changed,self.row,as_of=self.now))
        changed=copy.deepcopy(out);changed['investigations']['dossiers'][self.f.name]=[{}]
        self.assertIsNone(replay.resolve(changed,self.row,as_of=self.now))
        changed=copy.deepcopy(out);changed['public_discovery_leads'][self.f.key]['title']='other'
        self.assertIsNone(replay.resolve(changed,self.row,as_of=self.now))
        changed=copy.deepcopy(out);changed['native_source_receipt_history'][ids[0]]['frame']['job']='changed'
        self.assertIsNone(replay.resolve(changed,self.row,as_of=self.now))
        competing=copy.deepcopy(receipt);competing['frame']['job']='competing'
        out['native_source_receipt_history'][fingerprint(competing)]=competing
        self.assertIsNone(replay.resolve(out,self.row,as_of=self.now))

    def test_rejects_unbound_review_and_unmatched_quote(self):
        for mutation in ('ledger','task','quote','reviewer','run'):
            with self.subTest(mutation=mutation):
                req=copy.deepcopy(self.req);response=copy.deepcopy(self.response);origin=copy.deepcopy(self.origin)
                if mutation=='ledger':req['ledger_fingerprint']='e'*64
                if mutation=='task':req['tasks'][0]['task_id']='other'
                if mutation=='quote':response['decisions'][0]['quotes'][0]['quote']='made up completely unrelated words'
                if mutation=='reviewer':origin['reviewer_id']=12
                if mutation=='run':origin['run_id']='2'
                with self.assertRaises(ValueError):self.retain(req,response,origin)

    def test_insufficient_frame_only_consumes_exact_attempt(self):
        self.response['decisions'][0].update(decision='INSUFFICIENT',frame=None,quotes=[])
        out,ids=self.retain()
        self.assertEqual(len(ids),1)
        self.assertEqual({k:v for k,v in out.items() if k!='native_source_receipt_history'},self.f.state)
        self.assertIsNone(replay.resolve(out,self.row,as_of=self.now))
        self.assertTrue(replay.reviewed_insufficient(out,self.row,as_of=self.now))
        self.assertFalse(replay.reviewed_insufficient(out,self.row,as_of=self.now+timedelta(days=7)))
        changed=copy.deepcopy(out);changed['public_discovery_leads'][self.f.key]['title']='different'
        self.assertFalse(replay.reviewed_insufficient(changed,self.row,as_of=self.now))
        changed=copy.deepcopy(out);changed['native_source_receipt_history'][ids[0]]['source']['body_sha256']='e'*64
        self.assertFalse(replay.reviewed_insufficient(changed,self.row,as_of=self.now))

if __name__=='__main__':unittest.main()
