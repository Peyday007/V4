"""Mock protected GitHub metadata only; no genuine new run or review."""
import copy
import hashlib
import unittest
from . import test_v5_native_replay_origin_proposal as f

AUTH=f.load('native_origin_v2',f.BASE/'v5-native-replay-origin-v2-proposal.py')

class TransportAuthTests(unittest.TestCase):
    def setUp(self):
        self.f=f.OriginalNativeReviewTests();self.f.setUp()

    def prepare(self,*,mixed=False):
        t=self.f
        receipt={'protocol':'gb2_native_transport_checkpoint_v2','authority':'TRANSPORT_ONLY_REQUIRES_PROTECTED_ORIGINAL_AUTHENTICATION',
                 'ledger_fingerprint':t.pre['ledger_fingerprint'],'catalog_fingerprint':'b'*64,
                 'bundle_fingerprint':t.request['bundle_fingerprint'],'records':[], 'discovery_receipts':[],
                 'commercial_qualification':False,'rental_authorized':False,'paid_ready':0}
        t.pre.update(native_transport_checkpoint_fingerprint=f.gate.fingerprint(receipt),
                     native_transport_record_count=0,native_discovery_record_count=0)
        t.job['steps'].append({'name':'Export native transport checkpoint before review','conclusion':'success'})
        if not mixed:
            t.pre.update(native_scoped_association_count=0,native_constraint_association_count=0,native_frame_request_count=0)
            t.artifacts=[r for r in t.artifacts if r['name']==AUTH.RECEIPTS]
            for step in t.job['steps']:
                if step['name'].startswith('Native CPU-only') or step['name'].startswith('Export bounded unscoped'):step['conclusion']='skipped'
        self.receipt=receipt;self.archive(mixed)

    def archive(self,mixed):
        t=self.f
        files={'preflight-summary.json':t.pre,'native-transport-checkpoint.json':self.receipt}
        if mixed:files.update({'independent-preflight-summary.json':t.summary,'native-reviewed-disposition-summary.json':t.disposition})
        t.archives[1]=f.archive(files)
        art=t.artifacts[0];art['digest']='sha256:'+hashlib.sha256(t.archives[1]).hexdigest();art['size_in_bytes']=len(t.archives[1])

    def call(self,require_transport=True):
        return AUTH.authenticate(f.gate,f.RUN,1,f.SHA,'fixture-only',fetch=self.f.fetch,download=self.f.download,now=f.NOW,require_transport=require_transport)

    def test_exact_transport_only_no_review_or_rent(self):
        self.prepare()
        got=self.call()
        self.assertIsNone(got['source']);self.assertIsNone(got['frame'])
        self.assertEqual(got['transport']['receipt'],self.receipt)
        self.assertEqual(got['transport']['origin']['artifact_id'],1)
        self.assertEqual(self.f.calls,[1])

    def test_both_review_lanes_and_transport_share_exact_bundle(self):
        self.prepare(mixed=True)
        got=self.call()
        self.assertEqual(set(got),{'source','frame','transport'})
        self.assertEqual(self.f.calls,[1,2,3])

    def test_tampered_missing_or_wrong_step_refused(self):
        for k in ('fingerprint','bundle','counts','step','paid'):
            self.setUp();self.prepare(mixed=True)
            if k=='fingerprint':self.f.pre['native_transport_checkpoint_fingerprint']='0'*64
            if k=='bundle':
                self.receipt['bundle_fingerprint']='0'*64
                self.f.pre['native_transport_checkpoint_fingerprint']=f.gate.fingerprint(self.receipt)
            if k=='counts':self.f.pre['native_discovery_record_count']=1
            if k=='step':self.f.job['steps'][-1]['conclusion']='skipped'
            if k=='paid':
                self.receipt['paid_ready']=1
                self.f.pre['native_transport_checkpoint_fingerprint']=f.gate.fingerprint(self.receipt)
            self.archive(True)
            with self.subTest(k=k),self.assertRaises(ValueError):self.call()

    def test_legacy_only_allowed_explicitly(self):
        with self.assertRaises(ValueError):self.call()
        self.assertEqual(set(self.call(False)),{'source','frame'})

if __name__=='__main__':unittest.main()
