"""Synthetic same-round native discovery framing roundtrip; no market proof."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import native_frame_packet as frame_packet
import native_frame_replay as frame
import native_transport_replay as transport
import native_continuation_runner as runner
import runtime
from reviewed_source_priority import fingerprint
from exclusive_task_preflight import _window
import test_native_frame_context as fixtures

class DiscoveredFrameTests(unittest.TestCase):
    def setUp(self):
        f=fixtures.FrameContextTest();f.setUp();self.f=f
        f.bundle['native_only']=True
        f.bundle.setdefault('native_direct_transport_outcomes',[])
        self.stack=patch.multiple(runtime,mechanism_frontier=lambda *a,**k:([],{'selected':[f.task]}),
                                  decisive_source_request=lambda *a,**k:f.request)
        self.stack.start();self.addCleanup(self.stack.stop)
        self.receipt=transport.export(f.state,f.catalog,f.bundle)
        self.origin={'run_id':'222','run_attempt':'1','producer_sha':'a'*40,'artifact_id':42,'artifact_sha256':'b'*64,
                     'completed_at':'2026-12-26T06:00:00Z'}
        self.frame_origin={'run_id':'222','run_attempt':'1','producer_sha':'a'*40,'review_comment_id':42,
                           'reviewer_id':364682195,'review_issue':1781,'artifact_id':55}
        private=frame_packet.build(f.state,f.bundle,f.catalog)
        self.assertEqual(len(private['tasks']),1)
        quote='SYNTHETIC-ONLY hypothesis input for an independent courier delivery operator.'
        t=copy.deepcopy(private['tasks'][0]);body=t['sources'][0]
        t['sources']=[{'url':body['url'],'kind':body['kind'],'body_sha256':body['body_sha256'],
                       'quote_window_index':base64.b64encode(_window(quote,body['body_sha256'])).decode()}]
        self.request={'protocol':frame_packet.PUBLIC_REQUEST,'authority':frame_packet.PUBLIC_AUTHORITY,
                      'ledger_fingerprint':fingerprint(f.state),'catalog_fingerprint':fingerprint(f.catalog),
                      'bundle_fingerprint':fingerprint(f.bundle),'private_request_fingerprint':fingerprint(private),'tasks':[t],
                      'context':{'GITHUB_RUN_ID':'222','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':'a'*40},
                      'issued_at':'2026-12-26T05:58:00Z','commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        self.response={'protocol':frame_packet.RESPONSE,'request_fingerprint':fingerprint(private),'decisions':[{'id':t['id'],
            'decision':'HYPOTHESIS','frame':{'business':'Fixture independent operator','customer':'Fixture buyer','job':'Fixture delivery','biggest_doubt':'Actual cleared payment'},
            'quotes':[{'field':k,'url':body['url'],'body_sha256':body['body_sha256'],'quote':quote} for k in ('business','customer','job')],
            'reason':'Unverified fixture only.'}]}
        self.lane={'receipt':self.receipt,'origin':self.origin}
        self.resumed=transport.retain(f.state,f.catalog,self.receipt,self.origin)
    def test_discovered_frame_full_worker_retains_exact_new_lead(self):
        f=self.f
        packet={'source':None,'frame':{'request':self.request,'response':self.response,'origin':self.frame_origin,
                 'reviewed_at':'2026-12-26T06:01:00Z'},'transport':self.lane}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=[];hashes=[]
            for name,value in [('base',f.state),('catalog',{'sources':f.catalog}),('packet',packet)]:
                raw=json.dumps(value).encode();p=root/(name+'.json');p.write_bytes(raw);paths.append(p);hashes.append(hashlib.sha256(raw).hexdigest())
            out=root/'out';out.mkdir(mode=0o700)
            result=runner.advance(*paths,out,base_sha256=hashes[0],catalog_sha256=hashes[1],packet_sha256=hashes[2],
                expected_starting_state=fingerprint(f.state),selection_at='2026-12-26T05:55:00Z',next_selection_at='2026-12-26T06:02:00Z')
            self.assertEqual(result['frame_records'],1);state=json.loads((out/'ledger.json').read_text())
            lead=next(iter(state['public_discovery_leads'].values()))
            from native_selection_clock import at
            with at('2026-12-26T06:02:00Z'):
                self.assertEqual(frame.resolve(state,lead['row'])['frame']['job'],'Fixture delivery')
            self.assertEqual(state['investigations'],f.state['investigations']);self.assertEqual(state['claims'],f.state['claims'])
    def test_unbound_discovery_cannot_be_promoted(self):
        f=self.f
        with self.assertRaises(ValueError):frame.retain(f.state,f.catalog,self.request,self.response,self.frame_origin,'2026-12-26T06:01:00Z')
        for field in ('receipt','body','url'):
            req=copy.deepcopy(self.request);resp=copy.deepcopy(self.response);state=copy.deepcopy(self.resumed)
            if field=='receipt':state['native_source_receipt_history']={}
            if field=='body':req['tasks'][0]['sources'][0]['body_sha256']='0'*64
            if field=='url':
                req['tasks'][0]['sources'][0]['url']='https://example.org/foreign'
                for q in resp['decisions'][0]['quotes']:q['url']='https://example.org/foreign'
            with self.subTest(field=field),self.assertRaises(ValueError):
                frame.retain(f.state,f.catalog,req,resp,self.frame_origin,'2026-12-26T06:01:00Z',transport_lane=self.lane,transport_state=state)

if __name__=='__main__':unittest.main()
