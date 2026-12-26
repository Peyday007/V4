"""Controlled protected API cases: completed transport, review not completed."""
import copy
import hashlib
import unittest
from . import test_v5_native_replay_origin_v2_proposal as v2
from . import test_v5_native_replay_origin_proposal as f
AUTH=v2.AUTH

class PendingAuthTests(unittest.TestCase):
    def setUp(self):
        x=v2.TransportAuthTests();x.setUp();x.prepare(mixed=True);self.x=x;self.t=x.f
        # Synthetic complete transport rows, exact scope commitment only;
        # V4 structural task rederivation is separately tested.
        self.x.receipt['records']=[{'scope_sha256':'a'*64,'status':'READABLE_SCOPED_PENDING_REVIEW'},
                                   {'scope_sha256':'b'*64,'status':'READABLE_UNSCOPED_CONTEXT_ONLY'}]
        self.t.pre.update(native_transport_checkpoint_fingerprint=f.gate.fingerprint(self.x.receipt),
                          native_transport_record_count=2)
        self.x.archive(True)
    def call(self,allow=True):
        return AUTH.authenticate(f.gate,f.RUN,1,f.SHA,'fixture-only',fetch=self.t.fetch,download=self.t.download,now=f.NOW,
                                 require_transport=True,allow_pending=allow)
    def fail_source(self):
        for name,status in zip(AUTH.SOURCE_STEPS,['failure','skipped','skipped']):
            next(s for s in self.t.job['steps'] if s['name']==name)['conclusion']=status
        self.t.run['conclusion']='failure'
    def test_completed_transport_and_failed_source_retained_unresolved(self):
        self.fail_source()
        with self.assertRaises(ValueError):self.call(False)
        r=self.call();self.assertIsNone(r['source']);self.assertIsNotNone(r['frame'])
        hold=r['pending_reviews'][0]
        self.assertEqual(hold['lane'],'source');self.assertEqual(hold['scope_sha256s'],['a'*64])
        self.assertEqual(hold['request_fingerprint'],f.gate.fingerprint(self.t.request))
        self.assertFalse(hold['commercial_qualification'])
    def test_valid_frame_pending_response_does_not_prevent_completed_source(self):
        self.t.comments=[self.t.source_comment]
        r=self.call();self.assertIsNotNone(r['source']);self.assertIsNone(r['frame'])
        self.assertEqual(r['pending_reviews'][0]['reason'],'INDEPENDENT_FRAME_RESPONSE_PENDING')
    def test_successful_lane_missing_archive_or_tampering_never_pending_fallback(self):
        self.t.archives[2]+=b'tamper'
        with self.assertRaises(ValueError):self.call()
        self.setUp();self.t.artifacts=[a for a in self.t.artifacts if a['name']!=AUTH.SOURCE]
        with self.assertRaises(ValueError):self.call()
    def test_ambiguous_frame_response_never_pending_fallback(self):
        dup=copy.deepcopy(self.t.frame_comment);dup['id']=99;self.t.comments.append(dup)
        with self.assertRaises(ValueError):self.call()
    def test_failed_source_no_request_is_explicit_hold_only(self):
        self.fail_source();self.t.artifacts=[a for a in self.t.artifacts if a['name']!=AUTH.SOURCE]
        r=self.call();self.assertIsNone(r['source']);self.assertIsNone(r['pending_reviews'][0]['request_fingerprint'])

if __name__=='__main__':unittest.main()
